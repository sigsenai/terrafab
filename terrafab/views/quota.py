from terrafab.shortcuts import output_json


def quota(request, format=''):
    quota_status = getattr(request, 'quota_status', None)
    if quota_status is None:
        return output_json({'error': 'Quota is unavailable.', 'code': 500}, code=500)
    return output_json(quota_status.as_dict())
