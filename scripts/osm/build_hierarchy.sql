-- PostGIS staging pipeline for OSM administrative boundaries.
-- Run after loading africa-admin-boundaries.osm.pbf into
-- staging.osm_admin_boundaries_raw via ogr2ogr (multipolygons layer).
--
-- Example load (run on the host, not in Django):
--   ogr2ogr -f PostgreSQL \
--     "PG:host=localhost dbname=terrafab user=terrafab" \
--     /path/to/africa-admin-boundaries.osm.pbf multipolygons \
--     -nln staging.osm_admin_boundaries_raw -overwrite \
--     -lco GEOMETRY_NAME=geom -lco FID=osm_fid

CREATE SCHEMA IF NOT EXISTS staging;

CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS hstore;

DROP TABLE IF EXISTS staging.osm_admin_boundaries_clean CASCADE;

CREATE TABLE staging.osm_admin_boundaries_clean AS
SELECT
    osm_id::bigint AS osm_id,
    name,
    type,
    boundary,
    NULLIF(admin_level, '')::integer AS admin_level,
    other_tags,
    ST_Multi(ST_CollectionExtract(ST_MakeValid(geom), 3))::geometry(MultiPolygon, 4326) AS geom,
    ST_Area(ST_MakeValid(geom)::geography) AS area_m2,
    NULLIF((NULLIF(other_tags, '')::hstore -> 'ISO3166-1'), '') AS iso3166_1,
    NULLIF((NULLIF(other_tags, '')::hstore -> 'ISO3166-1:alpha2'), '') AS iso3166_1_alpha2,
    NULLIF((NULLIF(other_tags, '')::hstore -> 'ISO3166-2'), '') AS iso3166_2,
    NULLIF((NULLIF(other_tags, '')::hstore -> 'wikidata'), '') AS wikidata
FROM staging.osm_admin_boundaries_raw
WHERE boundary = 'administrative'
  AND NULLIF(admin_level, '') IS NOT NULL
  AND name IS NOT NULL
  AND geom IS NOT NULL
  AND NOT ST_IsEmpty(geom);

CREATE INDEX osm_admin_boundaries_clean_geom_idx
    ON staging.osm_admin_boundaries_clean USING GIST (geom);
CREATE INDEX osm_admin_boundaries_clean_admin_level_idx
    ON staging.osm_admin_boundaries_clean (admin_level);
CREATE INDEX osm_admin_boundaries_clean_osm_id_idx
    ON staging.osm_admin_boundaries_clean (osm_id);

DROP TABLE IF EXISTS staging.admin_level_mapping CASCADE;

CREATE TABLE staging.admin_level_mapping (
    country_code text NOT NULL,
    osm_admin_level integer NOT NULL,
    mapit_type_code text NOT NULL,
    mapit_type_name text NOT NULL,
    priority integer NOT NULL,
    PRIMARY KEY (country_code, osm_admin_level)
);

INSERT INTO staging.admin_level_mapping
    (country_code, osm_admin_level, mapit_type_code, mapit_type_name, priority)
VALUES
    ('*', 2, 'CTR', 'Country', 1),
    ('*', 3, 'REG', 'Region', 2),
    ('*', 4, 'ADM1', 'First-level administrative area', 3),
    ('*', 5, 'ADM15', 'Intermediate administrative area', 4),
    ('*', 6, 'ADM2', 'Second-level administrative area', 5),
    ('*', 7, 'ADM25', 'Intermediate local administrative area', 6),
    ('*', 8, 'ADM3', 'Third-level administrative area', 7),
    ('*', 9, 'ADM35', 'Minor local administrative area', 8),
    ('*', 10, 'ADM4', 'Fourth-level administrative area', 9);

INSERT INTO staging.admin_level_mapping
    (country_code, osm_admin_level, mapit_type_code, mapit_type_name, priority)
VALUES
    ('KE', 2, 'CTR', 'Country', 1),
    ('KE', 4, 'CTY', 'County', 2),
    ('KE', 6, 'SCD', 'Sub-county / constituency', 3),
    ('KE', 8, 'WRD', 'Ward', 4)
ON CONFLICT (country_code, osm_admin_level) DO UPDATE SET
    mapit_type_code = EXCLUDED.mapit_type_code,
    mapit_type_name = EXCLUDED.mapit_type_name,
    priority = EXCLUDED.priority;

DROP TABLE IF EXISTS staging.osm_admin_boundaries_with_country CASCADE;

CREATE TABLE staging.osm_admin_boundaries_with_country AS
WITH countries AS (
    SELECT osm_id, name, iso3166_1, iso3166_1_alpha2, geom
    FROM staging.osm_admin_boundaries_clean
    WHERE admin_level = 2
)
SELECT
    child.*,
    COALESCE(
        child.iso3166_1,
        child.iso3166_1_alpha2,
        CASE WHEN child.admin_level = 2 THEN child.iso3166_1_alpha2 END,
        country.iso3166_1,
        country.iso3166_1_alpha2
    ) AS country_code
FROM staging.osm_admin_boundaries_clean child
LEFT JOIN countries country
    ON child.admin_level <> 2
   AND ST_Contains(country.geom, ST_PointOnSurface(child.geom));

CREATE INDEX osm_admin_boundaries_with_country_geom_idx
    ON staging.osm_admin_boundaries_with_country USING GIST (geom);
CREATE INDEX osm_admin_boundaries_with_country_country_idx
    ON staging.osm_admin_boundaries_with_country (country_code);
CREATE INDEX osm_admin_boundaries_with_country_level_idx
    ON staging.osm_admin_boundaries_with_country (admin_level);

DROP TABLE IF EXISTS staging.osm_admin_boundary_hierarchy CASCADE;

CREATE TABLE staging.osm_admin_boundary_hierarchy AS
SELECT DISTINCT ON (child.osm_id)
    child.osm_id AS child_osm_id,
    child.name AS child_name,
    child.admin_level AS child_admin_level,
    child.country_code AS child_country_code,
    parent.osm_id AS parent_osm_id,
    parent.name AS parent_name,
    parent.admin_level AS parent_admin_level,
    parent.country_code AS parent_country_code
FROM staging.osm_admin_boundaries_with_country child
JOIN staging.osm_admin_boundaries_with_country parent
    ON parent.osm_id <> child.osm_id
   AND parent.country_code = child.country_code
   AND parent.admin_level < child.admin_level
   AND ST_Contains(parent.geom, ST_PointOnSurface(child.geom))
WHERE child.admin_level > 2
ORDER BY child.osm_id, parent.admin_level DESC, parent.area_m2 ASC;

CREATE INDEX osm_admin_boundary_hierarchy_child_idx
    ON staging.osm_admin_boundary_hierarchy (child_osm_id);
CREATE INDEX osm_admin_boundary_hierarchy_parent_idx
    ON staging.osm_admin_boundary_hierarchy (parent_osm_id);

DROP VIEW IF EXISTS staging.mapit_import_areas;

CREATE VIEW staging.mapit_import_areas AS
SELECT
    b.osm_id,
    b.name,
    b.admin_level,
    b.country_code,
    COALESCE(b.iso3166_1, b.iso3166_1_alpha2) AS iso3166_1,
    b.iso3166_2,
    b.wikidata,
    b.geom,
    b.area_m2,
    h.parent_osm_id,
    COALESCE(country_map.mapit_type_code, fallback_map.mapit_type_code) AS mapit_type_code,
    COALESCE(country_map.mapit_type_name, fallback_map.mapit_type_name) AS mapit_type_name
FROM staging.osm_admin_boundaries_with_country b
LEFT JOIN staging.osm_admin_boundary_hierarchy h
    ON h.child_osm_id = b.osm_id
LEFT JOIN staging.admin_level_mapping country_map
    ON country_map.country_code = b.country_code
   AND country_map.osm_admin_level = b.admin_level
LEFT JOIN staging.admin_level_mapping fallback_map
    ON fallback_map.country_code = '*'
   AND fallback_map.osm_admin_level = b.admin_level
WHERE COALESCE(country_map.mapit_type_code, fallback_map.mapit_type_code) IS NOT NULL
  AND b.country_code IS NOT NULL;
