from django.conf import settings
from django.contrib.gis.forms import OSMWidget


def get_admin_map_extent():
    return getattr(
        settings,
        'GIS_ADMIN_MAP_EXTENT',
        (-25.0, -35.0, 55.0, 38.0),
    )


class AfricaOSMWidget(OSMWidget):
    """OpenStreetMap widget constrained to Africa for Django admin geometry fields."""

    template_name = 'terrafab/gis/openlayers-osm.html'
    default_lon = getattr(settings, 'GIS_ADMIN_DEFAULT_LON', 20.0)
    default_lat = getattr(settings, 'GIS_ADMIN_DEFAULT_LAT', 2.0)
    default_zoom = getattr(settings, 'GIS_ADMIN_DEFAULT_ZOOM', 4)

    class Media:
        css = {
            'all': (
                'https://cdn.jsdelivr.net/npm/ol@v7.2.2/ol.css',
                'gis/css/ol3.css',
            )
        }
        js = (
            'https://cdn.jsdelivr.net/npm/ol@v7.2.2/dist/ol.js',
            'terrafab/gis/OLMapWidget.js',
        )

    def __init__(self, attrs=None):
        super().__init__(attrs)
        self.attrs['map_extent'] = get_admin_map_extent()
