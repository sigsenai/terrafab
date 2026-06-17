from terrafab.models import Area, CodeType, Country, Generation, NameType, Postcode, Type

GEONAMES_POSTCODE_SOURCE = 'Geonames.org'

ADD_TYPE_CODE = 'ADD'
ADD_TYPE_DESCRIPTION = 'PostCode centre'
KE_COUNTRY_CODE = 'KE'
KE_COUNTRY_NAME = 'Kenya'
CENTRE_CODE_TYPE = 'ke_pc_centre'
POSTCODE_CODE_TYPE = 'postcode'
NAME_TYPE_CODE = 'S'


def ensure_ke_catalog():
    try:
        country = Country.objects.get(code=KE_COUNTRY_CODE)
    except Country.DoesNotExist:
        country, _ = Country.objects.get_or_create(
            name=KE_COUNTRY_NAME,
            defaults={'code': KE_COUNTRY_CODE},
        )
        if country.code != KE_COUNTRY_CODE:
            country.code = KE_COUNTRY_CODE
            country.save(update_fields=['code'])
    add_type, _ = Type.objects.get_or_create(
        code=ADD_TYPE_CODE,
        defaults={'description': ADD_TYPE_DESCRIPTION},
    )
    NameType.objects.get_or_create(
        code=NAME_TYPE_CODE,
        defaults={'description': 'Standard name'},
    )
    centre_code_type, _ = CodeType.objects.get_or_create(
        code=CENTRE_CODE_TYPE,
        defaults={'description': 'Kenya postcode centre key'},
    )
    postcode_code_type, _ = CodeType.objects.get_or_create(
        code=POSTCODE_CODE_TYPE,
        defaults={'description': 'Postcode'},
    )
    generation = Generation.objects.filter(active=True).order_by('-id').first()
    if generation is None:
        generation = Generation.objects.create(
            description='Kenya initial',
            active=True,
        )
    return {
        'country': country,
        'add_type': add_type,
        'generation': generation,
        'centre_code_type': centre_code_type,
        'postcode_code_type': postcode_code_type,
        'name_type': NameType.objects.get(code=NAME_TYPE_CODE),
    }


def centre_area_code(postcode, name):
    return '%s|%s' % (postcode, name)


def get_or_create_postcode_centre_area(catalog, postcode, name):
    composite_code = centre_area_code(postcode, name)
    area = Area.objects.filter(
        type=catalog['add_type'],
        country=catalog['country'],
        codes__type=catalog['centre_code_type'],
        codes__code=composite_code,
    ).first()
    if area is None:
        area = Area.objects.create(
            name=name,
            type=catalog['add_type'],
            country=catalog['country'],
            generation_low=catalog['generation'],
            generation_high=catalog['generation'],
        )
        area.codes.create(type=catalog['centre_code_type'], code=composite_code)
        area.codes.create(type=catalog['postcode_code_type'], code=postcode)
        area.names.create(type=catalog['name_type'], name=name)
    elif area.name != name:
        area.name = name
        area.save(update_fields=['name'])
        area.names.update_or_create(
            type=catalog['name_type'],
            defaults={'name': name},
        )
    return area


def link_postcode_centre_area(catalog, postcode_value, name):
    try:
        postcode = Postcode.objects.get(postcode=postcode_value)
    except Postcode.DoesNotExist:
        return None, False

    area = get_or_create_postcode_centre_area(catalog, postcode_value, name)
    if not postcode.areas.filter(pk=area.pk).exists():
        postcode.areas.add(area)
        return area, True
    return area, False
