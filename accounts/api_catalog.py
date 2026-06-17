LEGACY_MAPIT_ENDPOINTS = [
    ('mapit_boundaries', 'GET', '/quota'),
    ('mapit_boundaries', 'GET', '/generations'),
    ('mapit_boundaries', 'GET', '/types'),
    ('mapit_boundaries', 'GET', '/postcode/{postcode}'),
    ('mapit_boundaries', 'GET', '/postcode/partial/{postcode}'),
    ('mapit_boundaries', 'GET', '/area/{area_id}'),
    ('mapit_boundaries', 'GET', '/area/{area_id}/example_postcode'),
    ('mapit_boundaries', 'GET', '/area/{area_id}/{relation}'),
    ('mapit_boundaries', 'GET', '/area/{srid}/{area_id}'),
    ('mapit_boundaries', 'GET', '/point/{srid}/{coordinates}'),
    ('mapit_boundaries', 'GET', '/point/{srid}/{coordinates}/box'),
    ('mapit_boundaries', 'GET', '/point/latlon/{coordinates}'),
    ('mapit_boundaries', 'GET', '/point/latlon/{coordinates}/box'),
    ('mapit_boundaries', 'GET', '/point/osgb/{coordinates}'),
    ('mapit_boundaries', 'GET', '/point/osgb/{coordinates}/box'),
    ('mapit_boundaries', 'GET', '/nearest/{srid}/{coordinates}'),
    ('mapit_boundaries', 'GET', '/areas/{selector}'),
    ('mapit_boundaries', 'GET', '/areas/{selector}/geometry'),
    ('mapit_boundaries', 'GET', '/areas/{srid}/{selector}'),
    ('mapit_boundaries', 'POST', '/areas'),
    ('mapit_boundaries', 'GET', '/code/{code_type}/{code_value}'),
]


def ensure_legacy_mapit_endpoints(apps=None):
    if apps is not None:
        ApiEndpointPattern = apps.get_model('accounts', 'ApiEndpointPattern')
        ApiProduct = apps.get_model('accounts', 'ApiProduct')
    else:
        from accounts.models import ApiEndpointPattern, ApiProduct

    products = {
        product.code: product
        for product in ApiProduct.objects.filter(
            code__in={product_code for product_code, _method, _path in LEGACY_MAPIT_ENDPOINTS}
        )
    }

    created = []
    for product_code, method, path_pattern in LEGACY_MAPIT_ENDPOINTS:
        product = products.get(product_code)
        if product is None:
            continue
        endpoint, was_created = ApiEndpointPattern.objects.get_or_create(
            product=product,
            method=method,
            path_pattern=path_pattern,
            defaults={'active': True},
        )
        if was_created:
            created.append(endpoint)
    return created
