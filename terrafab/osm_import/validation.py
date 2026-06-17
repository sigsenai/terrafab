from django.conf import settings
from django.db import connection


class StagingNotReady(Exception):
    pass


def _schema_exists(schema):
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT EXISTS (
                SELECT 1
                FROM information_schema.schemata
                WHERE schema_name = %s
            )
            """,
            [schema],
        )
        return bool(cursor.fetchone()[0])


def _table_exists(schema, table):
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT EXISTS (
                SELECT 1
                FROM information_schema.tables
                WHERE table_schema = %s
                  AND table_name = %s
            )
            """,
            [schema, table],
        )
        return bool(cursor.fetchone()[0])


def build_ogr2ogr_pg_dsn():
    database = settings.DATABASES['default']
    parts = [
        'dbname=%s' % database['NAME'],
        'user=%s' % database['USER'],
    ]
    if database.get('PASSWORD'):
        parts.append('password=%s' % database['PASSWORD'])
    if database.get('HOST'):
        parts.append('host=%s' % database['HOST'])
    if database.get('PORT'):
        parts.append('port=%s' % database['PORT'])
    return ' '.join(parts)


def build_ogr2ogr_command(pbf_path):
    pbf_path = pbf_path or '/path/to/kenya-latest.osm.pbf'
    return (
        'ogr2ogr -f PostgreSQL \\\n'
        '  "PG:%s" \\\n'
        '  %s multipolygons \\\n'
        '  -nln staging.osm_admin_boundaries_raw -overwrite \\\n'
        '  -lco GEOMETRY_NAME=geom -lco FID=osm_fid'
    ) % (build_ogr2ogr_pg_dsn(), pbf_path)


def fetch_staging_status():
    status = {
        'schema_exists': _schema_exists('staging'),
        'raw_table_exists': _table_exists('staging', 'osm_admin_boundaries_raw'),
        'raw_row_count': None,
        'import_view_exists': staging_view_exists(),
        'import_row_count': None,
        'ready': False,
    }
    with connection.cursor() as cursor:
        if status['raw_table_exists']:
            cursor.execute('SELECT COUNT(*) FROM staging.osm_admin_boundaries_raw')
            status['raw_row_count'] = cursor.fetchone()[0]
        if status['import_view_exists']:
            cursor.execute('SELECT COUNT(*) FROM staging.mapit_import_areas')
            status['import_row_count'] = cursor.fetchone()[0]
    status['ready'] = bool(
        status['import_view_exists'] and status['import_row_count']
    )
    return status


def staging_not_ready_message():
    status = fetch_staging_status()
    if status['ready']:
        return None
    if not status['raw_table_exists']:
        return (
            'staging.osm_admin_boundaries_raw does not exist. '
            'Download an OSM extract (e.g. kenya-latest.osm.pbf from Geofabrik) '
            'and load it with ogr2ogr, then run '
            'python manage.py terrafab_setup_osm_staging.'
        )
    if not status['import_view_exists']:
        return (
            'staging.mapit_import_areas does not exist. '
            'Run python manage.py terrafab_setup_osm_staging to build the import view.'
        )
    return 'staging.mapit_import_areas is empty. Reload OSM data and re-run terrafab_setup_osm_staging.'


def staging_view_exists():
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT EXISTS (
                SELECT 1
                FROM information_schema.views
                WHERE table_schema = 'staging'
                  AND table_name = 'mapit_import_areas'
            )
            """
        )
        return bool(cursor.fetchone()[0])


def _count_query(base_filter, where_sql, params):
    if where_sql:
        return (
            f'SELECT COUNT(*) FROM staging.mapit_import_areas {where_sql} AND {base_filter}',
            params,
        )
    return (
        f'SELECT COUNT(*) FROM staging.mapit_import_areas WHERE {base_filter}',
        params,
    )


def fetch_staging_summary(country_code=None, min_admin_level=None, max_admin_level=None):
    message = staging_not_ready_message()
    if message:
        raise StagingNotReady(message)

    filters = []
    params = []
    if country_code:
        filters.append('country_code = %s')
        params.append(country_code)
    if min_admin_level is not None:
        filters.append('admin_level >= %s')
        params.append(min_admin_level)
    if max_admin_level is not None:
        filters.append('admin_level <= %s')
        params.append(max_admin_level)
    where_sql = ('WHERE ' + ' AND '.join(filters)) if filters else ''

    summary = {
        'total_rows': 0,
        'by_admin_level': [],
        'by_country_level': [],
        'missing_parents': 0,
        'unmapped_types': 0,
        'invalid_geometries': 0,
        'duplicate_osm_ids': 0,
    }

    with connection.cursor() as cursor:
        cursor.execute(
            f'SELECT COUNT(*) FROM staging.mapit_import_areas {where_sql}',
            params,
        )
        summary['total_rows'] = cursor.fetchone()[0]

        cursor.execute(
            f"""
            SELECT admin_level, COUNT(*)
            FROM staging.mapit_import_areas
            {where_sql}
            GROUP BY admin_level
            ORDER BY admin_level
            """,
            params,
        )
        summary['by_admin_level'] = cursor.fetchall()

        cursor.execute(
            f"""
            SELECT country_code, admin_level, COUNT(*)
            FROM staging.mapit_import_areas
            {where_sql}
            GROUP BY country_code, admin_level
            ORDER BY country_code, admin_level
            """,
            params,
        )
        summary['by_country_level'] = cursor.fetchall()

        query, query_params = _count_query(
            'admin_level > 2 AND parent_osm_id IS NULL',
            where_sql,
            params,
        )
        cursor.execute(query, query_params)
        summary['missing_parents'] = cursor.fetchone()[0]

        query, query_params = _count_query('mapit_type_code IS NULL', where_sql, params)
        cursor.execute(query, query_params)
        summary['unmapped_types'] = cursor.fetchone()[0]

        query, query_params = _count_query('NOT ST_IsValid(geom)', where_sql, params)
        cursor.execute(query, query_params)
        summary['invalid_geometries'] = cursor.fetchone()[0]

        cursor.execute(
            f"""
            SELECT COUNT(*) FROM (
                SELECT osm_id
                FROM staging.mapit_import_areas
                {where_sql}
                GROUP BY osm_id
                HAVING COUNT(*) > 1
            ) duplicates
            """,
            params,
        )
        summary['duplicate_osm_ids'] = cursor.fetchone()[0]

    return summary


def format_staging_summary(summary):
    lines = [
        'Staging rows: %d' % summary['total_rows'],
        '',
        'By admin level:',
    ]
    for admin_level, count in summary['by_admin_level']:
        lines.append('  level %s: %d' % (admin_level, count))
    lines.extend([
        '',
        'Missing parents (admin_level > 2): %d' % summary['missing_parents'],
        'Unmapped types: %d' % summary['unmapped_types'],
        'Invalid geometries: %d' % summary['invalid_geometries'],
        'Duplicate OSM IDs in view: %d' % summary['duplicate_osm_ids'],
    ])
    return '\n'.join(lines)
