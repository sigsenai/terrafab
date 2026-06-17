from django.urls import include, path, re_path
from django.views.generic import RedirectView
from django.conf import settings
from django.shortcuts import render

from accounts.views import pricing
from terrafab.views.playground import playground

from terrafab.api_urls import (
    get_api_version_mounts,
    get_billing_api_mounts,
    get_legacy_mapit_redirect_patterns,
    mapit_api_urlpatterns,
)

handler500 = 'terrafab.shortcuts.json_500'

urlpatterns = [
    path('login/', RedirectView.as_view(pattern_name='account_login', query_string=True), name='site_login'),
    path('signup/', RedirectView.as_view(pattern_name='account_signup', query_string=True), name='site_signup'),
    path(
        'password/reset/',
        RedirectView.as_view(pattern_name='account_reset_password', query_string=True),
        name='site_password_reset',
    ),
    re_path(r'^$', render, {'template_name': 'terrafab/index.html'}, 'terrafab_index'),
    re_path(r'^licensing$', render, {'template_name': 'terrafab/licensing.html'}),
    re_path(r'^overview$', render, {'template_name': 'terrafab/overview.html'}),
    re_path(r'^pricing/?$', pricing, name='terrafab_pricing'),
    re_path(r'^playground/?$', playground, name='terrafab_playground'),
]

# Legacy unversioned MapIt API routes (backward compatible with existing clients).
urlpatterns += mapit_api_urlpatterns(named=True)

# Permanent redirects from removed /mapit/ URL prefixes.
urlpatterns += get_legacy_mapit_redirect_patterns()

# Versioned MapIt API routes for API-key access and billing middleware.
for mount_prefix in get_api_version_mounts():
    urlpatterns.append(
        re_path(
            r'^%s' % mount_prefix,
            include(mapit_api_urlpatterns(named=False)),
        )
    )

# Versioned billing API (Stripe checkout and customer portal sessions).
for mount_prefix in get_billing_api_mounts():
    urlpatterns.append(
        re_path(
            r'^%s' % mount_prefix,
            include('accounts.api_urls'),
        )
    )

# Include app-specific urls
if settings.MAPIT_COUNTRY == 'IT':
    urlpatterns.append(
        re_path(r'^', include('terrafab_it.urls')),
    )
