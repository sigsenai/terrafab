from dataclasses import dataclass, field

from django.conf import settings
from django.contrib.gis.geos import GEOSGeometry
from django.db import connection, transaction

from terrafab.management.command_utils import save_polygons
from terrafab.models import Area, CodeType, Country, Generation, NameType, Type
from terrafab.osm_import.validation import (
    StagingNotReady,
    fetch_staging_summary,
    format_staging_summary,
    staging_not_ready_message,
    staging_view_exists,
)


OSM_CODE_TYPES = (
    ('osm_rel', 'OpenStreetMap relation'),
    ('iso3166_1', 'ISO 3166-1 alpha-2'),
    ('iso3166_2', 'ISO 3166-2'),
    ('wikidata', 'Wikidata'),
)

DEFAULT_AREA_TYPES = (
    ('CTR', 'Country'),
    ('REG', 'Region'),
    ('ADM1', 'First-level administrative area'),
    ('ADM15', 'Intermediate administrative area'),
    ('ADM2', 'Second-level administrative area'),
    ('ADM25', 'Intermediate local administrative area'),
    ('ADM3', 'Third-level administrative area'),
    ('ADM35', 'Minor local administrative area'),
    ('ADM4', 'Fourth-level administrative area'),
    ('CTY', 'County'),
    ('SCD', 'Sub-county / constituency'),
    ('WRD', 'Ward'),
)


class Error(Exception):
    pass


@dataclass
class ImportStats:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    skipped: int = 0
    warnings: list = field(default_factory=list)
    committed: bool = False

    def as_lines(self):
        create_label = 'Created' if self.committed else 'Would create'
        update_label = 'Updated' if self.committed else 'Would update'
        return [
            '%s: %d' % (create_label, self.created),
            '%s: %d' % (update_label, self.updated),
            'Unchanged: %d' % self.unchanged,
            'Skipped: %d' % self.skipped,
        ]


class Parameters:
    def __init__(
        self,
        commit,
        generation,
        country_code,
        min_admin_level,
        max_admin_level,
        activate_generation,
        replace_geometry,
    ):
        self.commit = commit
        self.generation = generation
        self.country_code = country_code or None
        self.min_admin_level = min_admin_level
        self.max_admin_level = max_admin_level
        self.activate_generation = activate_generation
        self.replace_geometry = replace_geometry

    def validate(self):
        if self.generation is None:
            return None
        if self.generation.active:
            return 'Choose an inactive generation for imports.'
        if self.activate_generation and not self.commit:
            return 'Activate generation is only available when commit is enabled.'
        if (
            self.min_admin_level is not None
            and self.max_admin_level is not None
            and self.min_admin_level > self.max_admin_level
        ):
            return 'Minimum admin level cannot be greater than maximum admin level.'
        return None

    def __repr__(self):
        return (
            '{commit=%r, generation=%r, country_code=%r, min_admin_level=%r, '
            'max_admin_level=%r, activate_generation=%r, replace_geometry=%r}'
            % (
                self.commit,
                self.generation,
                self.country_code,
                self.min_admin_level,
                self.max_admin_level,
                self.activate_generation,
                self.replace_geometry,
            )
        )


def ensure_import_catalog():
    name_type, _ = NameType.objects.get_or_create(
        code='osm',
        defaults={'description': 'OpenStreetMap'},
    )
    code_types = {}
    for code, description in OSM_CODE_TYPES:
        code_types[code], _ = CodeType.objects.get_or_create(
            code=code,
            defaults={'description': description},
        )
    area_types = {}
    for code, description in DEFAULT_AREA_TYPES:
        area_types[code], _ = Type.objects.get_or_create(
            code=code,
            defaults={'description': description},
        )
    return {
        'name_type': name_type,
        'code_types': code_types,
        'area_types': area_types,
    }


def fetch_import_rows(parameters):
    message = staging_not_ready_message()
    if message:
        raise StagingNotReady(message)
    filters = []
    params = []
    if parameters.country_code:
        filters.append('country_code = %s')
        params.append(parameters.country_code)
    if parameters.min_admin_level is not None:
        filters.append('admin_level >= %s')
        params.append(parameters.min_admin_level)
    if parameters.max_admin_level is not None:
        filters.append('admin_level <= %s')
        params.append(parameters.max_admin_level)
    where_sql = ('WHERE ' + ' AND '.join(filters)) if filters else ''
    query = f"""
        SELECT
            osm_id,
            name,
            admin_level,
            country_code,
            iso3166_1,
            iso3166_2,
            wikidata,
            parent_osm_id,
            mapit_type_code,
            mapit_type_name,
            ST_AsEWKB(geom) AS geom_ewkb
        FROM staging.mapit_import_areas
        {where_sql}
        ORDER BY admin_level, osm_id
    """
    with connection.cursor() as cursor:
        cursor.execute(query, params)
        columns = [col[0] for col in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]


def find_area_by_osm_rel(osm_id):
    return Area.objects.filter(
        codes__type__code='osm_rel',
        codes__code=str(osm_id),
    ).order_by('-generation_high').first()


def geometry_from_row(row):
    geom = GEOSGeometry(memoryview(row['geom_ewkb']))
    target_srid = settings.MAPIT_AREA_SRID
    if geom.srid != target_srid:
        geom.transform(target_srid)
    return geom


def upsert_codes(area, row, code_types, commit):
    code_values = {
        'osm_rel': str(row['osm_id']),
        'iso3166_1': row.get('iso3166_1') or None,
        'iso3166_2': row.get('iso3166_2') or None,
        'wikidata': row.get('wikidata') or None,
    }
    for code_type_code, value in code_values.items():
        if not value:
            continue
        code_type = code_types[code_type_code]
        if commit:
            area.codes.update_or_create(
                type=code_type,
                defaults={'code': value},
            )


def import_row(row, parameters, catalog, osm_id_to_area, stats, logger):
    area_type = catalog['area_types'].get(row['mapit_type_code'])
    if area_type is None:
        stats.skipped += 1
        stats.warnings.append(
            'Skipping OSM %s: unknown area type %s'
            % (row['osm_id'], row['mapit_type_code'])
        )
        return None

    country_code = row['country_code']
    try:
        country = Country.objects.get(code=country_code)
    except Country.DoesNotExist:
        country, _ = Country.objects.get_or_create(
            code=country_code,
            defaults={'name': country_code},
        )

    parent_area = None
    parent_osm_id = row.get('parent_osm_id')
    if parent_osm_id:
        parent_area = osm_id_to_area.get(parent_osm_id)
        if parent_area is None:
            parent_area = find_area_by_osm_rel(parent_osm_id)
        if parent_area is None:
            stats.warnings.append(
                'OSM %s (%s): parent relation %s not found yet'
                % (row['osm_id'], row['name'], parent_osm_id)
            )

    area = find_area_by_osm_rel(row['osm_id'])
    created = area is None
    changed = created

    if logger:
        action = 'create' if created else 'update'
        logger.info(
            '  %s OSM %s (%s, level %s, type %s)'
            % (action, row['osm_id'], row['name'], row['admin_level'], row['mapit_type_code'])
        )

    if not created:
        changed = (
            area.name != row['name']
            or area.type_id != area_type.id
            or area.country_id != country.id
            or area.parent_area_id != (parent_area.id if parent_area else None)
            or area.generation_high_id != parameters.generation.id
        )

    if not parameters.commit:
        if created:
            stats.created += 1
        elif changed:
            stats.updated += 1
        else:
            stats.unchanged += 1
        osm_id_to_area[row['osm_id']] = area or Area(name=row['name'])
        return area

    if created:
        area = Area.objects.create(
            name=row['name'],
            type=area_type,
            country=country,
            parent_area=parent_area,
            generation_low=parameters.generation,
            generation_high=parameters.generation,
        )
        stats.created += 1
    else:
        area.name = row['name']
        area.type = area_type
        area.country = country
        area.parent_area = parent_area
        if area.generation_low_id is None:
            area.generation_low = parameters.generation
        area.generation_high = parameters.generation
        if changed:
            area.save()
            stats.updated += 1
        else:
            stats.unchanged += 1

    area.names.update_or_create(
        type=catalog['name_type'],
        defaults={'name': row['name']},
    )
    upsert_codes(area, row, catalog['code_types'], commit=True)

    if parameters.replace_geometry or created:
        geom = geometry_from_row(row)
        save_polygons({area.id: (area, [geom])}, write_to_stdout=False)

    osm_id_to_area[row['osm_id']] = area
    return area


def activate_generation(generation, logger=None):
    if generation.active:
        return
    generation.active = True
    generation.save(update_fields=['active'])
    if logger:
        logger.info('Activated %s' % generation)


def run(parameters, logger=None):
    err = parameters.validate()
    if err:
        raise Error(err)

    summary = fetch_staging_summary(
        country_code=parameters.country_code,
        min_admin_level=parameters.min_admin_level,
        max_admin_level=parameters.max_admin_level,
    )
    if logger:
        logger.info(format_staging_summary(summary))
        if not parameters.commit:
            logger.info('Trial run: no database changes will be saved.')

    catalog = ensure_import_catalog()
    rows = fetch_import_rows(parameters)
    stats = ImportStats(committed=parameters.commit)

    if logger:
        logger.info('Importing %d staging rows into %s' % (len(rows), parameters.generation))

    osm_id_to_area = {}

    import_rows = import_row
    if parameters.commit:
        transaction_context = transaction.atomic
    else:
        from contextlib import nullcontext
        transaction_context = nullcontext

    with transaction_context():
        for row in rows:
            import_rows(row, parameters, catalog, osm_id_to_area, stats, logger)

        if parameters.commit and parameters.activate_generation:
            activate_generation(parameters.generation, logger=logger)

    if logger:
        prefix = 'Import' if parameters.commit else 'Trial run'
        logger.info('%s complete.' % prefix)
        for line in stats.as_lines():
            logger.info(line)
        if stats.warnings:
            logger.info('Warnings (%d):' % len(stats.warnings))
            for warning in stats.warnings[:50]:
                logger.info('  %s' % warning)
            if len(stats.warnings) > 50:
                logger.info('  ... and %d more' % (len(stats.warnings) - 50))

    return stats
