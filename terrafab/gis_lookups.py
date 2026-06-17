from django.db.models import Exists, OuterRef, Q

from terrafab.models import GeometrySubdivided


def envelope_covers_q(location):
    """Areas whose geometry bounding box contains ``location`` (/box lookups)."""
    return Q(
        Exists(
            GeometrySubdivided.objects.filter(
                geometry__area_id=OuterRef('pk'),
            ).extra(
                where=[
                    'ST_Covers(ST_Envelope(division), ST_GeomFromText(%s, %s))',
                ],
                params=[location.wkt, location.srid],
            )
        )
    )
