from datetime import datetime

from django.conf import settings

from accounts.models import PlanLimit


DEFAULT_WINDOW_SECONDS = 180
DEFAULT_LIMIT_PER_WINDOW = 180

PRODUCT_RATE_LIMIT_METRICS = {
    'tiles': PlanLimit.TILE_REQUESTS,
    'martin_tiles': PlanLimit.TILE_REQUESTS,
    'autocomplete': PlanLimit.AUTOCOMPLETE_REQUESTS,
    'geocoding': PlanLimit.GEOCODING_REQUESTS,
    'pelias_search': PlanLimit.GEOCODING_REQUESTS,
    'reverse_geocoding': PlanLimit.REVERSE_GEOCODING_REQUESTS,
    'mapit_boundaries': PlanLimit.MAPIT_BOUNDARY_REQUESTS,
    'bulk_exports': PlanLimit.BULK_EXPORTS,
}


def get_default_window_seconds():
    return int(getattr(settings, 'DEFAULT_PLAN_RATE_LIMIT_WINDOW_SECONDS', DEFAULT_WINDOW_SECONDS))


def get_default_limit_per_window():
    return int(getattr(settings, 'DEFAULT_PLAN_RATE_LIMIT_PER_WINDOW', DEFAULT_LIMIT_PER_WINDOW))


def metric_for_product(product):
    return PRODUCT_RATE_LIMIT_METRICS.get(product.code)


def fixed_window_start(now, window_seconds):
    timestamp = int(now.timestamp())
    aligned = timestamp - (timestamp % window_seconds)
    return datetime.fromtimestamp(aligned, tz=now.tzinfo)


def plan_limit_windows(plan_limit, now):
    windows = []

    if plan_limit.limit_per_window is not None and plan_limit.window_seconds:
        windows.append((
            plan_limit.window_seconds,
            fixed_window_start(now, plan_limit.window_seconds),
            plan_limit.limit_per_window,
        ))
    if plan_limit.limit_per_minute is not None:
        windows.append((60, now.replace(second=0, microsecond=0), plan_limit.limit_per_minute))
    if plan_limit.limit_per_day is not None:
        windows.append((86400, now.replace(hour=0, minute=0, second=0, microsecond=0), plan_limit.limit_per_day))
    if plan_limit.limit_per_month is not None:
        windows.append((
            2592000,
            now.replace(day=1, hour=0, minute=0, second=0, microsecond=0),
            plan_limit.limit_per_month,
        ))

    return windows


def ensure_default_limit_for_product(plan, product):
    metric = metric_for_product(product)
    if metric is None:
        return None

    limit, _created = PlanLimit.objects.get_or_create(
        plan=plan,
        metric=metric,
        defaults={
            'limit_per_window': get_default_limit_per_window(),
            'window_seconds': get_default_window_seconds(),
        },
    )
    return limit


def ensure_default_limits_for_plan(plan):
    created_limits = []
    for feature in plan.features.filter(enabled=True).select_related('product'):
        limit = ensure_default_limit_for_product(plan, feature.product)
        if limit is not None:
            created_limits.append(limit)
    return created_limits
