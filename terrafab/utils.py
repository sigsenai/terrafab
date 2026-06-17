import re

from django.conf import settings

from terrafab import countries
from terrafab.postcode_validation import (
    canonical_postcode as generic_canonical_postcode,
    is_valid_partial_postcode as generic_is_valid_partial_postcode,
    is_valid_postcode as generic_is_valid_postcode,
)


re_number = r'[+-]?(?:\d*\.)?\d+'


def country_postcode_validation_enabled():
    return getattr(settings, 'MAPIT_COUNTRY_POSTCODE_VALIDATION', False)


def canonical_postcode(postcode):
    if country_postcode_validation_enabled() and hasattr(countries, 'canonical_postcode'):
        return countries.canonical_postcode(postcode)
    return generic_canonical_postcode(postcode)


def is_valid_postcode(postcode):
    pc = re.sub(r'\s+', '', postcode.upper())

    if country_postcode_validation_enabled() and hasattr(countries, 'is_valid_postcode'):
        return countries.is_valid_postcode(pc)
    return generic_is_valid_postcode(pc)


def is_valid_partial_postcode(postcode):
    pc = re.sub(r'\s+', '', postcode.upper())

    if country_postcode_validation_enabled() and hasattr(countries, 'is_valid_partial_postcode'):
        return countries.is_valid_partial_postcode(pc)
    return generic_is_valid_partial_postcode(pc)
