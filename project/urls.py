from django.urls import include, path
from django.contrib import admin

handler500 = 'terrafab.shortcuts.json_500'

urlpatterns = [
    path('accounts/', include('accounts.urls')),
    path('accounts/', include('allauth.urls')),
    path('dashboard/', include('accounts.customer_urls')),
    path('platform/', include('accounts.admin_urls')),
    path('', include('terrafab.urls')),
    path('admin/', admin.site.urls),
]
