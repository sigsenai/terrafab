from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


def user_can_access_platform_admin(user):
    return user.is_active and (
        user.is_superuser
        or user.has_perm('accounts.access_platform_admin')
    )


def user_can_manage_platform_settings(user):
    return user.is_active and (
        user.is_superuser
        or user.has_perm('accounts.manage_platform_settings')
    )


def platform_admin_required(view_func):
    @login_required
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not user_can_access_platform_admin(request.user):
            raise PermissionDenied
        return view_func(request, *args, **kwargs)

    return wrapper


def platform_settings_required(view_func):
    @login_required
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not user_can_manage_platform_settings(request.user):
            raise PermissionDenied
        return view_func(request, *args, **kwargs)

    return wrapper
