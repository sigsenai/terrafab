from django.urls import path

from accounts import views


urlpatterns = [
    path('', views.customer_dashboard, name='customer_dashboard'),
    path(
        'organizations/<slug:slug>/',
        views.organization_detail,
        name='customer_organization_detail',
    ),
    path(
        'organizations/<slug:slug>/api-keys/',
        views.organization_api_keys,
        name='customer_organization_api_keys',
    ),
    path(
        'organizations/<slug:slug>/invite/',
        views.invite_member,
        name='customer_invite_member',
    ),
    path(
        'organizations/<slug:slug>/members/<int:membership_id>/',
        views.update_member,
        name='customer_update_member',
    ),
    path(
        'organizations/<slug:slug>/transfer-owner/',
        views.transfer_owner,
        name='customer_transfer_owner',
    ),
    path(
        'organizations/<slug:slug>/api-keys/create/',
        views.create_api_key,
        name='customer_create_api_key',
    ),
    path(
        'organizations/<slug:slug>/api-keys/<int:api_key_id>/revoke/',
        views.revoke_api_key,
        name='customer_revoke_api_key',
    ),
    path(
        'organizations/<slug:slug>/api-keys/<int:api_key_id>/hosts/add/',
        views.add_api_key_allowed_host,
        name='customer_add_api_key_allowed_host',
    ),
    path(
        'organizations/<slug:slug>/api-keys/<int:api_key_id>/hosts/<int:host_id>/remove/',
        views.remove_api_key_allowed_host,
        name='customer_remove_api_key_allowed_host',
    ),
    path(
        'organizations/<slug:slug>/api-keys/<int:api_key_id>/rotate/',
        views.rotate_api_key,
        name='customer_rotate_api_key',
    ),
    path(
        'organizations/<slug:slug>/billing/checkout/',
        views.start_billing_checkout,
        name='customer_billing_checkout',
    ),
    path(
        'organizations/<slug:slug>/billing/portal/',
        views.open_billing_portal,
        name='customer_billing_portal',
    ),
    path(
        'invitations/<str:token>/',
        views.accept_invitation,
        name='customer_accept_invitation',
    ),
]
