from reversion.revisions import is_registered, register

from accounts.models import (
    ApiEndpointPattern,
    ApiKey,
    ApiKeyAllowedHost,
    ApiKeyVersionAccess,
    ApiProduct,
    ApiVersion,
    BillingAccount,
    Organization,
    OrganizationInvitation,
    OrganizationMembership,
    Plan,
    PlanFeature,
    PlanLimit,
    Subscription,
    User,
)
from terrafab.models import Area, Code, Country, Generation, Name, NameType, Postcode, Type, CodeType


def _register(model, **kwargs):
    if not is_registered(model):
        register(model, **kwargs)


def register_versioned_models():
    for model in (
        User,
        Organization,
        OrganizationMembership,
        OrganizationInvitation,
        Plan,
        PlanFeature,
        PlanLimit,
        ApiProduct,
        ApiEndpointPattern,
        ApiVersion,
        ApiKey,
        ApiKeyAllowedHost,
        ApiKeyVersionAccess,
        BillingAccount,
        Subscription,
        Country,
        Type,
        NameType,
        CodeType,
        Generation,
    ):
        _register(model)

    _register(Area, follow=('names', 'codes'))
    _register(Name)
    _register(Code)
    _register(Postcode, follow=('areas',))
