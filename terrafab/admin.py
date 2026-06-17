from django.contrib import admin
from django.utils.html import format_html
from reversion.admin import VersionAdmin

from terrafab.gis_admin import AfricaGISModelAdmin
from terrafab.models import Area, Code, Name, Generation, Geometry, Postcode, Type, NameType, CodeType, Country


class VersionedAfricaGISModelAdmin(VersionAdmin, AfricaGISModelAdmin):
    pass


class NameInline(admin.TabularInline):
    model = Name


class CodeInline(admin.TabularInline):
    model = Code


class AreaAdmin(VersionedAfricaGISModelAdmin):
    list_filter = ('type', 'country')
    list_display = ('name', 'type', 'country', 'generation_low', 'generation_high', 'parent_area', 'geometries_link')
    search_fields = ('name', 'names__name', 'codes__code')
    raw_id_fields = ('parent_area',)
    inlines = [
        NameInline,
        CodeInline,
    ]

    def geometries_link(self, obj):
        return format_html('<a href="../geometry/?area=%d">Shapes</a>' % obj.id)


class GeometryAdmin(AfricaGISModelAdmin):
    list_display = ('id', 'area', 'area_type', 'source')
    list_filter = ('area__type',)
    search_fields = ('area__name',)
    raw_id_fields = ('area',)

    @admin.display(description='Area type', ordering='area__type__code')
    def area_type(self, obj):
        return obj.area.type


class GenerationAdmin(VersionedAfricaGISModelAdmin):
    list_display = ('id', 'active', 'created', 'description')
    search_fields = ('description',)


class PostcodeAdmin(VersionedAfricaGISModelAdmin):
    list_display = ('postcode', 'source')
    search_fields = ['postcode', 'source']
    raw_id_fields = ('areas',)


class TypeAdmin(VersionedAfricaGISModelAdmin):
    pass


class NameTypeAdmin(VersionedAfricaGISModelAdmin):
    pass


class CodeTypeAdmin(VersionedAfricaGISModelAdmin):
    pass


class CountryAdmin(VersionedAfricaGISModelAdmin):
    search_fields = ('name', 'code')


admin.site.register(Area, AreaAdmin)
admin.site.register(Geometry, GeometryAdmin)
admin.site.register(Generation, GenerationAdmin)
admin.site.register(Postcode, PostcodeAdmin)
admin.site.register(Type, TypeAdmin)
admin.site.register(CodeType, CodeTypeAdmin)
admin.site.register(NameType, NameTypeAdmin)
admin.site.register(Country, CountryAdmin)
