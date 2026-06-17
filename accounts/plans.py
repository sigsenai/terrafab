from decimal import Decimal

from django.urls import reverse

from accounts.models import PlanLimit


METRIC_SUMMARY_LABELS = {
    PlanLimit.TILE_REQUESTS: 'tile requests',
    PlanLimit.AUTOCOMPLETE_REQUESTS: 'autocomplete requests',
    PlanLimit.GEOCODING_REQUESTS: 'geocoding requests',
    PlanLimit.REVERSE_GEOCODING_REQUESTS: 'reverse geocoding requests',
    PlanLimit.MAPIT_BOUNDARY_REQUESTS: 'calls',
    PlanLimit.BULK_EXPORTS: 'bulk exports',
    PlanLimit.STORED_PROJECTS: 'stored projects',
    PlanLimit.API_KEYS: 'API keys',
}


def summarize_plan_limit(limit):
    metric = METRIC_SUMMARY_LABELS.get(limit.metric, limit.get_metric_display().lower())

    if limit.limit_per_month is not None:
        return 'Max %s %s per month' % ('{:,}'.format(limit.limit_per_month), metric)
    if limit.limit_per_day is not None:
        return 'Max %s %s per day' % ('{:,}'.format(limit.limit_per_day), metric)
    if limit.limit_per_window is not None and limit.window_seconds:
        period = _format_window_period(limit.window_seconds)
        return 'Max %s %s per %s' % ('{:,}'.format(limit.limit_per_window), metric, period)
    if limit.limit_per_minute is not None:
        return 'Max %s %s per minute' % ('{:,}'.format(limit.limit_per_minute), metric)
    return None


def _format_window_period(window_seconds):
    if window_seconds == 60:
        return 'minute'
    if window_seconds % 60 == 0:
        minutes = window_seconds // 60
        if minutes == 1:
            return 'minute'
        return '%s minutes' % minutes
    return '%s seconds' % window_seconds


def plan_feature_bullets(feature):
    lines = feature.description_lines
    if lines:
        return lines
    return [feature.product.name]


def plan_pricing_bullets(plan):
    bullets = []
    for feature in plan.features.all():
        if not feature.enabled:
            continue
        bullets.extend(plan_feature_bullets(feature))
    for limit in plan.limits.all():
        summary = summarize_plan_limit(limit)
        if summary:
            bullets.append(summary)
    return bullets


def plan_signup_url(plan=None):
    if plan is not None and not plan.is_free and Decimal(plan.price_usd) > 0:
        return '%s?plan=%s' % (reverse('signup_wizard_plan'), plan.code)
    return reverse('account_signup')


def plan_pricing_cta(plan, user):
    if user.is_authenticated:
        return ('Manage subscription', reverse('customer_dashboard'))

    signup_url = plan_signup_url(plan)

    if not plan.is_free and Decimal(plan.price_usd) > 0:
        return ('Sign up', signup_url)

    if plan.is_free:
        return ('Sign up free', signup_url)

    return ('Contact us', signup_url)
