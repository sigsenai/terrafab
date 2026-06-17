from django.urls import path

from accounts import password_reset_views, signup_views, views


urlpatterns = [
    path('signup/', signup_views.signup_step_credentials, name='account_signup'),
    path('signup/plan/', signup_views.signup_step_plan, name='signup_wizard_plan'),
    path('signup/details/', signup_views.signup_step_details, name='signup_wizard_details'),
    path('signup/verify/', signup_views.signup_verify, name='signup_wizard_verify'),
    path('signup/resend/', signup_views.signup_resend_code, name='signup_wizard_resend'),
    path('password/reset/', password_reset_views.password_reset_request, name='account_reset_password'),
    path('password/reset/verify/', password_reset_views.password_reset_verify, name='password_reset_verify'),
    path(
        'password/reset/password/',
        password_reset_views.password_reset_set_password,
        name='account_complete_password_reset',
    ),
    path('password/reset/resend/', password_reset_views.password_reset_resend, name='password_reset_resend'),
    path(
        'checkout/',
        views.create_billing_checkout_session,
        name='billing_checkout',
    ),
    path(
        'portal/',
        views.create_billing_portal_session,
        name='billing_portal',
    ),
    path(
        'stripe/webhook/',
        views.stripe_webhook,
        name='billing_stripe_webhook',
    ),
]
