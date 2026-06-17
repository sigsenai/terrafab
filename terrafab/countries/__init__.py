from django.conf import settings

if settings.MAPIT_COUNTRY == 'GB':
    from terrafab_gb.countries import *  # noqa
elif settings.MAPIT_COUNTRY == 'NO':
    from terrafab_no.countries import *  # noqa
elif settings.MAPIT_COUNTRY == 'IT':
    from terrafab_it.countries import *  # noqa
elif settings.MAPIT_COUNTRY == 'SE':
    from terrafab_se.countries import *  # noqa
elif settings.MAPIT_COUNTRY == 'ZA':
    from terrafab_za.countries import *  # noqa
elif settings.MAPIT_COUNTRY == 'KE':
    from terrafab.countries.ke import *  # noqa
elif settings.MAPIT_COUNTRY == 'Global':
    from terrafab_global.countries import *  # noqa
