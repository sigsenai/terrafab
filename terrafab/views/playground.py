from django.db.models import Count
from django.shortcuts import render

from terrafab.models import Area, Code, Generation
from terrafab.playground_catalog import (
    PLAYGROUND_ENDPOINT_GROUPS,
    PLAYGROUND_QUERY_PARAMS,
)


def _playground_samples():
    samples = {
        'area_id': '123',
        'area_ids': '1,2,3',
        'type': 'ADM0',
        'name': 'Nairobi',
        'postcode': '00100',
        'postcode_partial': '001',
        'lat': '-1.2921',
        'lon': '36.8219',
        'x': '36.8219',
        'y': '-1.2921',
        'srid': '4326',
        'code_type': 'osm_rel',
        'code_value': '12345',
    }

    area_with_geometry = (
        Area.objects.annotate(geometry_count=Count('polygons'))
        .filter(geometry_count__gt=0)
        .order_by('id')
        .first()
    )
    if area_with_geometry is not None:
        samples['area_id'] = str(area_with_geometry.id)
        samples['area_ids'] = str(area_with_geometry.id)
    else:
        first_area = Area.objects.order_by('id').values_list('id', flat=True).first()
        if first_area is not None:
            samples['area_id'] = str(first_area)
            samples['area_ids'] = str(first_area)

    first_type = Area.objects.order_by('type__code').values_list('type__code', flat=True).first()
    if first_type:
        samples['type'] = first_type

    first_code = Code.objects.select_related('type').order_by('id').first()
    if first_code is not None:
        samples['code_type'] = first_code.type.code
        samples['code_value'] = first_code.code

    return samples


def _playground_generations():
    return [
        {
            'id': generation.id,
            'description': generation.description,
            'active': generation.active,
        }
        for generation in Generation.objects.all().order_by('id')
    ]


def playground(request):
    return render(
        request,
        'terrafab/playground.html',
        {
            'endpoint_groups': PLAYGROUND_ENDPOINT_GROUPS,
            'query_params': PLAYGROUND_QUERY_PARAMS,
            'samples': _playground_samples(),
            'generations': _playground_generations(),
        },
    )
