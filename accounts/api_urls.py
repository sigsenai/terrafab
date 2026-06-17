from django.urls import path

from accounts import views


urlpatterns = [
    path(
        'checkout/',
        views.create_billing_checkout_session,
        name='api_billing_checkout',
    ),
    path(
        'portal/',
        views.create_billing_portal_session,
        name='api_billing_portal',
    ),
]
