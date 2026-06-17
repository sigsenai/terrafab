from django.contrib.gis.admin import GISModelAdmin

from terrafab.gis_widgets import AfricaOSMWidget


class AfricaGISModelAdmin(GISModelAdmin):
    gis_widget = AfricaOSMWidget
