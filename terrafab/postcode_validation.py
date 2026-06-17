import re

POSTCODE_MAX_LENGTH = 16


def normalize_postcode(postcode):
    return re.sub(r'\s+', '', postcode.strip().upper())


def canonical_postcode(postcode):
    return normalize_postcode(postcode)


def is_valid_postcode(postcode):
    normalized = normalize_postcode(postcode)
    if not normalized:
        return False
    if len(normalized) > POSTCODE_MAX_LENGTH:
        return False
    return re.match(r'^[A-Z0-9]+$', normalized) is not None


def is_valid_partial_postcode(postcode):
    normalized = normalize_postcode(postcode)
    if not normalized:
        return False
    if len(normalized) >= POSTCODE_MAX_LENGTH:
        return False
    return re.match(r'^[A-Z0-9]+$', normalized) is not None
