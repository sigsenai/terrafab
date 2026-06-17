from django.db import migrations


PLATFORM_PERMISSIONS = [
    ('access_platform_admin', 'Can access platform admin'),
    ('manage_platform_settings', 'Can manage platform settings'),
    ('view_support_dashboard', 'Can view support dashboard'),
    ('manage_organizations', 'Can manage organizations'),
    ('impersonate_users', 'Can impersonate users'),
    ('read_audit_logs', 'Can read audit logs'),
]

IDENTITY_GROUPS = {
    'Platform Admins': [
        'access_platform_admin',
        'manage_platform_settings',
        'view_support_dashboard',
        'manage_organizations',
        'impersonate_users',
        'read_audit_logs',
    ],
    'Support Users': [
        'access_platform_admin',
        'view_support_dashboard',
        'read_audit_logs',
    ],
    'Organization Owners': [],
    'Organization Admins': [],
    'Developers': [],
    'Billing Users': [],
    'API Consumers': [],
}

API_PRODUCTS = [
    ('tiles', 'Tiles'),
    ('autocomplete', 'Autocomplete'),
    ('geocoding', 'Geocoding'),
    ('reverse_geocoding', 'Reverse geocoding'),
    ('mapit_boundaries', 'MapIt boundaries'),
    ('pelias_search', 'Pelias search'),
    ('martin_tiles', 'Martin tiles'),
    ('bulk_exports', 'Bulk exports'),
]

API_ENDPOINTS = [
    ('tiles', 'GET', '/v1/tiles/{source}/{z}/{x}/{y}'),
    ('autocomplete', 'GET', '/v1/search/autocomplete'),
    ('geocoding', 'GET', '/v1/search'),
    ('reverse_geocoding', 'GET', '/v1/reverse'),
    ('mapit_boundaries', 'GET', '/v1/mapit/areas/{id}'),
    ('mapit_boundaries', 'GET', '/v1/mapit/areas/{id}/geometry'),
    ('pelias_search', 'GET', '/v1/pelias/search'),
    ('martin_tiles', 'GET', '/v1/martin/{source}/{z}/{x}/{y}'),
    ('bulk_exports', 'GET', '/v1/bulk/{resource}'),
]


def seed_identity_groups(apps, schema_editor):
    ContentType = apps.get_model('contenttypes', 'ContentType')
    Group = apps.get_model('auth', 'Group')
    Permission = apps.get_model('auth', 'Permission')

    content_type, _ = ContentType.objects.get_or_create(
        app_label='accounts',
        model='platformaccess',
    )

    permissions = {}
    for codename, name in PLATFORM_PERMISSIONS:
        permission, _ = Permission.objects.get_or_create(
            content_type=content_type,
            codename=codename,
            defaults={'name': name},
        )
        permissions[codename] = permission

    for group_name, permission_codenames in IDENTITY_GROUPS.items():
        group, _ = Group.objects.get_or_create(name=group_name)
        if permission_codenames:
            group.permissions.add(
                *[permissions[codename] for codename in permission_codenames]
            )


def seed_api_catalog(apps, schema_editor):
    ApiEndpointPattern = apps.get_model('accounts', 'ApiEndpointPattern')
    ApiProduct = apps.get_model('accounts', 'ApiProduct')
    ApiVersion = apps.get_model('accounts', 'ApiVersion')

    products = {}
    for code, name in API_PRODUCTS:
        product, _ = ApiProduct.objects.get_or_create(
            code=code,
            defaults={'name': name},
        )
        products[code] = product

    ApiVersion.objects.get_or_create(version='v1')

    for product_code, method, path_pattern in API_ENDPOINTS:
        ApiEndpointPattern.objects.get_or_create(
            product=products[product_code],
            method=method,
            path_pattern=path_pattern,
        )


def unseed_identity_groups(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('contenttypes', '0002_remove_content_type_name'),
        ('auth', '0012_alter_user_first_name_max_length'),
        ('accounts', '0002_platformaccess_apiproduct_apiversion_organization_and_more'),
    ]

    operations = [
        migrations.RunPython(seed_identity_groups, unseed_identity_groups),
        migrations.RunPython(seed_api_catalog, migrations.RunPython.noop),
    ]
