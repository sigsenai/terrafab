from dataclasses import dataclass
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from accounts.models import PlanLimit, RateLimitBucket
from accounts.rate_limits import plan_limit_windows


@dataclass(frozen=True)
class QuotaStatus:
    current: int
    limit: int | None
    metric: str

    def as_dict(self):
        payload = {'current': self.current}
        if self.limit is not None:
            payload['limit'] = self.limit
        return payload


def add_quota_headers(response, quota):
    if quota is None or quota.limit is None:
        return response
    response['X-Quota-Current'] = str(quota.current)
    response['X-Quota-Limit'] = str(quota.limit)
    return response


def get_plan_limit(plan, metric):
    try:
        return plan.limits.get(metric=metric)
    except PlanLimit.DoesNotExist:
        return None


def primary_window(plan_limit, now):
    windows = plan_limit_windows(plan_limit, now)
    if not windows:
        return None
    return min(windows, key=lambda window: window[0])


def get_bucket(organization, api_key, metric, client_key, window_seconds, window_start):
    return RateLimitBucket.objects.filter(
        organization=organization,
        api_key=api_key,
        client_key=client_key,
        metric=metric,
        window_start=window_start,
        window_seconds=window_seconds,
    ).first()


def get_quota_status(organization, api_key, plan, metric, client_key=''):
    plan_limit = get_plan_limit(plan, metric)
    if plan_limit is None:
        return QuotaStatus(current=0, limit=None, metric=metric)

    window = primary_window(plan_limit, timezone.now())
    if window is None:
        return QuotaStatus(current=0, limit=None, metric=metric)

    window_seconds, window_start, limit = window
    bucket = get_bucket(
        organization,
        api_key,
        metric,
        client_key,
        window_seconds,
        window_start,
    )
    current = bucket.count if bucket is not None else 0
    return QuotaStatus(current=current, limit=limit, metric=metric)


def consume_rate_limits(organization, api_key, plan, metric, client_key=''):
    now = timezone.now()
    plan_limit = get_plan_limit(plan, metric)
    if plan_limit is None:
        return True, None, QuotaStatus(current=0, limit=None, metric=metric)

    windows = plan_limit_windows(plan_limit, now)
    if not windows:
        return True, None, QuotaStatus(current=0, limit=None, metric=metric)

    primary = primary_window(plan_limit, now)

    with transaction.atomic():
        buckets = []
        for window_seconds, window_start, limit in windows:
            bucket, _ = RateLimitBucket.objects.select_for_update().get_or_create(
                organization=organization,
                api_key=api_key,
                client_key=client_key,
                metric=metric,
                window_start=window_start,
                window_seconds=window_seconds,
                defaults={'count': 0},
            )
            buckets.append((bucket, limit))

        exceeded_buckets = [
            bucket
            for bucket, limit in buckets
            if bucket.count >= limit
        ]
        if exceeded_buckets:
            retry_after = min(
                seconds_until_window_reset(bucket.window_start, bucket.window_seconds, now)
                for bucket in exceeded_buckets
            )
            quota = quota_from_bucket(primary, buckets)
            return False, retry_after, quota

        for bucket, _limit in buckets:
            bucket.count += 1
            bucket.save(update_fields=['count', 'updated_at'])

    quota = quota_from_bucket(primary, buckets)
    return True, None, quota


def quota_from_bucket(primary, buckets):
    window_seconds, window_start, limit = primary
    for bucket, bucket_limit in buckets:
        if (
            bucket.window_seconds == window_seconds
            and bucket.window_start == window_start
            and bucket_limit == limit
        ):
            return QuotaStatus(
                current=bucket.count,
                limit=limit,
                metric=bucket.metric,
            )
    bucket, limit = buckets[0]
    return QuotaStatus(current=bucket.count, limit=limit, metric=bucket.metric)


def seconds_until_window_reset(window_start, window_seconds, now):
    reset_at = window_start + timedelta(seconds=window_seconds)
    return max(1, int((reset_at - now).total_seconds()))
