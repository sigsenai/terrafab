from django.conf import settings
from django.urls import re_path

from terrafab.utils import re_number as number
from terrafab.views import areas, postcodes, quota

format_end = r'(?:\.(?P<format>html|json))?'
map_format_end = r'(?:\.(?P<format>map\.html|html|json))?'
data_format_end = r'\.(?P<format>kml|geojson)'


def _name(value, named):
    return value if named else None


def mapit_api_urlpatterns(*, named=False):
    return [
    re_path(
        r'^quota%s$' % format_end,
        quota.quota,
        name=_name('terrafab-quota', named),
    ),
    re_path(
        r'^generations%s$' % format_end,
        areas.generations,
        {},
        name=_name('terrafab_generations', named),
    ),
    re_path(
        r'^types%s$' % format_end,
        areas.types,
        {},
        name=_name('terrafab_types', named),
    ),
    re_path(r'^postcode/$', postcodes.form_submitted),
    re_path(
        r'^postcode/(?P<postcode>[A-Za-z0-9 +]+)%s$' % map_format_end,
        postcodes.postcode,
        name=_name('terrafab-postcode', named),
    ),
    re_path(
        r'^postcode/partial/(?P<postcode>[A-Za-z0-9 ]+)%s$' % map_format_end,
        postcodes.partial_postcode,
        name=_name('terrafab-postcode-partial', named),
    ),
    re_path(
        r'^area/(?P<area_id>[0-9A-Z]+)%s$' % map_format_end,
        areas.area,
        name=_name('area', named),
    ),
    re_path(
        r'^area/(?P<area_id>[0-9]+)/example_postcode%s$' % map_format_end,
        postcodes.example_postcode_for_area,
    ),
    re_path(
        r'^area/(?P<area_id>[0-9]+)/children%s$' % map_format_end,
        areas.area_children,
    ),
    re_path(
        r'^area/(?P<area_id>[0-9]+)/children%s$' % data_format_end,
        areas.area_children,
    ),
    re_path(r'^area/(?P<area_id>[0-9]+)/geometry$', areas.area_geometry),
    re_path(
        r'^area/(?P<area_id>[0-9]+)/touches%s$' % map_format_end,
        areas.area_touches,
    ),
    re_path(
        r'^area/(?P<area_id>[0-9]+)/overlaps%s$' % map_format_end,
        areas.area_overlaps,
    ),
    re_path(
        r'^area/(?P<area_id>[0-9]+)/covers%s$' % map_format_end,
        areas.area_covers,
    ),
    re_path(
        r'^area/(?P<area_id>[0-9]+)/covered%s$' % map_format_end,
        areas.area_covered,
    ),
    re_path(
        r'^area/(?P<area_id>[0-9]+)/coverlaps%s$' % map_format_end,
        areas.area_coverlaps,
    ),
    re_path(
        r'^area/(?P<area_id>[0-9]+)/intersects%s$' % map_format_end,
        areas.area_intersects,
    ),
    re_path(
        r'^area/(?P<area_id>[0-9A-Z]+)\.(?P<format>kml|geojson|wkt)$',
        areas.area_polygon,
        name=_name('area_polygon', named),
    ),
    re_path(
        r'^area/(?P<srid>[0-9]+)/(?P<area_id>[0-9]+)\.(?P<format>kml|json|geojson|wkt)$',
        areas.area_polygon,
    ),
    re_path(r'^point/$', areas.point_form_submitted),
    re_path(
        r'^point/(?P<srid>[0-9]+)/(?P<x>%s),(?P<y>%s)(?:/(?P<bb>box))?%s$'
        % (number, number, map_format_end),
        areas.areas_by_point,
        name=_name('areas-by-point', named),
    ),
    re_path(
        r'^point/latlon/(?P<lat>%s),(?P<lon>%s)(?:/(?P<bb>box))?%s$'
        % (number, number, map_format_end),
        areas.areas_by_point_latlon,
        name=_name('areas-by-point-latlon', named),
    ),
    re_path(
        r'^point/osgb/(?P<e>%s),(?P<n>%s)(?:/(?P<bb>box))?%s$'
        % (number, number, map_format_end),
        areas.areas_by_point_osgb,
        name=_name('areas-by-point-osgb', named),
    ),
    re_path(
        r'^nearest/(?P<srid>[0-9]+)/(?P<x>%s),(?P<y>%s)%s$' % (number, number, map_format_end),
        postcodes.nearest,
    ),
    re_path(
        r'^areas/(?P<area_ids>[0-9]+(?:,[0-9]+)*)%s$' % map_format_end,
        areas.areas,
    ),
    re_path(
        r'^areas/(?P<area_ids>[0-9]+(?:,[0-9]+)*)%s$' % data_format_end,
        areas.areas_polygon,
    ),
    re_path(
        r'^areas/(?P<srid>[0-9]+)/(?P<area_ids>[0-9]+(?:,[0-9]+)*)%s$' % data_format_end,
        areas.areas_polygon,
    ),
    re_path(
        r'^areas/(?P<area_ids>[0-9]+(?:,[0-9]+)*)/geometry$',
        areas.areas_geometry,
    ),
    re_path(
        r'^areas/(?P<type>[A-Z0-9,]*[A-Z0-9]+)%s$' % map_format_end,
        areas.areas_by_type,
    ),
    re_path(
        r'^areas/(?P<type>[A-Z0-9,]*[A-Z0-9]+)%s$' % data_format_end,
        areas.areas_by_type,
    ),
    re_path(
        r'^areas/(?P<name>.+?)%s$' % map_format_end,
        areas.areas_by_name,
    ),
    re_path(r'^areas$', areas.deal_with_POST, {'call': 'areas'}),
    re_path(
        r'^code/(?P<code_type>[^/]+)/(?P<code_value>[^/]+?)%s$' % format_end,
        areas.area_from_code,
    ),
    ]


def get_api_version_mounts():
    version = getattr(settings, 'MAPIT_PUBLIC_API_VERSION', 'v1')
    return (
        '%s/' % version,
        'api/%s/' % version,
        '%s/boundaries/' % version,
        'api/%s/boundaries/' % version,
    )


def get_legacy_mapit_redirect_patterns():
    from django.views.generic import RedirectView

    version = getattr(settings, 'MAPIT_PUBLIC_API_VERSION', 'v1')
    return [
        re_path(
            r'^api/%s/mapit/(?P<rest>.*)$' % version,
            RedirectView.as_view(
                url='/api/%s/%%(rest)s' % version,
                permanent=True,
                query_string=True,
            ),
        ),
        re_path(
            r'^%s/mapit/(?P<rest>.*)$' % version,
            RedirectView.as_view(
                url='/%s/%%(rest)s' % version,
                permanent=True,
                query_string=True,
            ),
        ),
    ]


def get_billing_api_mounts():
    version = getattr(settings, 'MAPIT_PUBLIC_API_VERSION', 'v1')
    return (
        '%s/billing/' % version,
        'api/%s/billing/' % version,
    )
