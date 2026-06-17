from django.urls import path

from accounts import views


urlpatterns = [
    path('', views.staff_dashboard, name='staff_dashboard'),
    path(
        'connections/',
        views.platform_connections,
        name='platform_connections',
    ),
]
