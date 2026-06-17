import json

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.db import transaction
from django.http import Http404, HttpResponse, HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from accounts.api_key_hosts import attach_allowed_hosts, parse_allowed_hostnames
from accounts.billing import (
    BillingError,
    assign_free_subscription,
    construct_webhook_event,
    create_checkout_session,
    create_portal_session,
    get_default_free_plan,
    handle_stripe_event,
    user_can_manage_billing,
)
from accounts.forms import MartinConnectionForm, PeliasConnectionForm
from accounts.models import (
    ApiKey,
    ApiKeyAllowedHost,
    AuditLog,
    BillingAccount,
    ExternalServiceConnection,
    Organization,
    OrganizationInvitation,
    OrganizationMembership,
    Plan,
    Subscription,
)
from accounts.permissions import (
    platform_admin_required,
    user_can_access_platform_admin,
    user_can_manage_platform_settings,
)
from accounts.platform_services import probe_service_connection


INVITABLE_ROLES = (
    OrganizationMembership.ADMIN,
    OrganizationMembership.DEVELOPER,
    OrganizationMembership.BILLING,
    OrganizationMembership.VIEWER,
)

MANAGE_API_KEY_ROLES = (
    OrganizationMembership.OWNER,
    OrganizationMembership.ADMIN,
    OrganizationMembership.DEVELOPER,
)


@login_required
@require_POST
def create_billing_checkout_session(request):
    payload = get_payload(request)
    organization = get_organization_or_response(payload.get('organization'))
    if isinstance(organization, JsonResponse):
        return organization
    if not user_can_manage_billing(request.user, organization):
        return billing_error('forbidden', 'You cannot manage billing for this organization.', 403)

    plan = Plan.objects.filter(code=payload.get('plan'), active=True).first()
    if plan is None:
        return billing_error('plan_not_found', 'Plan not found.', 404)

    if plan.is_free:
        try:
            assign_free_subscription(organization, plan)
        except BillingError as error:
            return billing_error('billing_not_configured', str(error), 400)
        return JsonResponse({
            'url': default_success_url(request),
            'free_plan': True,
        })

    try:
        session = create_checkout_session(
            organization=organization,
            plan=plan,
            user=request.user,
            success_url=payload.get('success_url') or default_success_url(request),
            cancel_url=payload.get('cancel_url') or default_cancel_url(request),
        )
    except BillingError as error:
        return billing_error('billing_not_configured', str(error), 400)

    return JsonResponse({'url': session.url, 'id': session.id})


@login_required
@require_POST
def create_billing_portal_session(request):
    payload = get_payload(request)
    organization = get_organization_or_response(payload.get('organization'))
    if isinstance(organization, JsonResponse):
        return organization
    if not user_can_manage_billing(request.user, organization):
        return billing_error('forbidden', 'You cannot manage billing for this organization.', 403)

    try:
        session = create_portal_session(
            organization=organization,
            return_url=payload.get('return_url') or default_success_url(request),
        )
    except BillingError as error:
        return billing_error('billing_not_configured', str(error), 400)

    return JsonResponse({'url': session.url, 'id': session.id})


@csrf_exempt
@require_POST
def stripe_webhook(request):
    signature = request.META.get('HTTP_STRIPE_SIGNATURE', '')
    try:
        event = construct_webhook_event(request.body, signature)
    except Exception as error:
        return billing_error('invalid_webhook', str(error), 400)

    handle_stripe_event(event)
    return HttpResponse(status=204)


def get_payload(request):
    if request.content_type.startswith('application/json'):
        try:
            return json.loads(request.body.decode('utf-8') or '{}')
        except ValueError:
            return {}
    return request.POST


def get_organization_or_response(identifier):
    if not identifier:
        return billing_error('organization_required', 'Organization is required.', 400)
    organization = Organization.objects.filter(slug=identifier).first()
    if organization is None and str(identifier).isdigit():
        organization = Organization.objects.filter(pk=identifier).first()
    if organization is None:
        return billing_error('organization_not_found', 'Organization not found.', 404)
    return organization


def billing_error(code, message, status):
    return JsonResponse({'error': {'code': code, 'message': message}}, status=status)


def default_success_url(request):
    return request.build_absolute_uri(reverse('customer_dashboard'))


def default_cancel_url(request):
    return request.build_absolute_uri(reverse('customer_dashboard'))


def user_is_staff(user):
    return user.is_staff or user.is_superuser


@login_required
@user_passes_test(user_is_staff)
def staff_dashboard(request):
    User = get_user_model()
    return render(
        request,
        'accounts/staff_dashboard.html',
        {
            'organization_count': Organization.objects.count(),
            'user_count': User.objects.count(),
            'active_api_key_count': ApiKey.objects.filter(active=True).count(),
            'recent_audit_logs': AuditLog.objects.select_related(
                'actor',
                'organization',
            ).order_by('-occurred_at')[:15],
            'can_access_platform_admin': user_can_access_platform_admin(request.user),
        },
    )


@platform_admin_required
def platform_connections(request):
    pelias = ExternalServiceConnection.get_for_service(ExternalServiceConnection.PELIAS)
    martin = ExternalServiceConnection.get_for_service(ExternalServiceConnection.MARTIN)
    can_manage = user_can_manage_platform_settings(request.user)
    pelias_form = PeliasConnectionForm(instance=pelias)
    martin_form = MartinConnectionForm(instance=martin)

    if request.method == 'POST':
        if not can_manage:
            return HttpResponseForbidden('You cannot manage platform settings.')

        action = request.POST.get('action', 'save')
        service = request.POST.get('service')

        if action == 'test':
            if service not in (
                ExternalServiceConnection.PELIAS,
                ExternalServiceConnection.MARTIN,
            ):
                messages.error(request, 'Choose a valid service to test.')
                return redirect('platform_connections')

            connection = ExternalServiceConnection.get_for_service(service)
            ok, message = probe_service_connection(connection)
            if ok:
                messages.success(request, '%s: %s' % (connection.get_service_display(), message))
            else:
                messages.error(request, '%s: %s' % (connection.get_service_display(), message))
            return redirect('platform_connections')

        if service == ExternalServiceConnection.PELIAS:
            pelias_form = PeliasConnectionForm(request.POST, instance=pelias)
            if pelias_form.is_valid():
                save_service_connection(request, pelias_form)
                messages.success(request, 'Pelias connection settings saved.')
                return redirect('platform_connections')
        elif service == ExternalServiceConnection.MARTIN:
            martin_form = MartinConnectionForm(request.POST, instance=martin)
            if martin_form.is_valid():
                save_service_connection(request, martin_form)
                messages.success(request, 'Martin connection settings saved.')
                return redirect('platform_connections')
        else:
            messages.error(request, 'Choose a valid service to update.')

    return render(
        request,
        'accounts/platform_connections.html',
        {
            'pelias': pelias,
            'martin': martin,
            'pelias_form': pelias_form,
            'martin_form': martin_form,
            'can_manage': can_manage,
        },
    )


def save_service_connection(request, form):
    connection = form.save(commit=False)
    api_key = form.cleaned_data.get('api_key')
    if api_key:
        connection.api_key = api_key
    connection.updated_by = request.user
    connection.save()
    return connection


@login_required
def customer_dashboard(request):
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        if not name:
            messages.error(request, 'Organization name is required.')
            return redirect('customer_dashboard')

        organization = create_customer_organization(name, request.user, request)
        messages.success(request, 'Created %s.' % organization.name)
        return redirect('customer_organization_detail', slug=organization.slug)

    memberships = (
        OrganizationMembership.objects.select_related('organization')
        .filter(user=request.user, active=True, organization__active=True)
        .order_by('organization__name')
    )
    pending_invitations = OrganizationInvitation.objects.filter(
        email=request.user.email,
        accepted_at__isnull=True,
        expires_at__gt=timezone.now(),
    ).select_related('organization')
    organization_summaries = [
        build_organization_summary(request.user, membership)
        for membership in memberships
    ]
    return render(
        request,
        'accounts/dashboard.html',
        {
            'memberships': memberships,
            'organization_summaries': organization_summaries,
            'pending_invitations': pending_invitations,
            'billing_enabled': is_billing_enabled(),
        },
    )


@login_required
def organization_detail(request, slug):
    organization = get_accessible_organization(request.user, slug)
    membership = get_user_membership(request.user, organization)
    context = build_organization_context(request, organization, membership)
    context['active_section'] = 'overview'
    return render(request, 'accounts/organization_detail.html', context)


@login_required
def organization_api_keys(request, slug):
    organization = get_accessible_organization(request.user, slug)
    membership = get_user_membership(request.user, organization)
    context = build_organization_base_context(request, organization, membership)
    context.update(
        {
            'active_section': 'api_keys',
            'api_keys': organization.api_keys.select_related('created_by').prefetch_related(
                'allowed_hosts'
            ).order_by('-created_at'),
            'issued_api_key': pop_issued_api_key(request, organization),
        }
    )
    return render(request, 'accounts/api_keys.html', context)


@login_required
@require_POST
def create_api_key(request, slug):
    organization = get_accessible_organization(request.user, slug)
    if not can_manage_api_keys(request.user, organization):
        return HttpResponseForbidden('You cannot manage API keys for this organization.')

    name = request.POST.get('name', '').strip()
    if not name:
        messages.error(request, 'API key name is required.')
        return redirect('customer_organization_api_keys', slug=organization.slug)

    description = request.POST.get('description', '').strip()
    allowed_hosts_raw = request.POST.get('allowed_hosts', '')
    hostnames, host_errors = parse_allowed_hostnames(allowed_hosts_raw)
    if host_errors:
        for error in host_errors:
            messages.error(request, error)
        return redirect('customer_organization_api_keys', slug=organization.slug)

    api_key, raw_key = ApiKey.issue_key(
        organization=organization,
        name=name,
        created_by=request.user,
        description=description,
    )
    if hostnames:
        attach_allowed_hosts(api_key, hostnames)
    store_issued_api_key(request, organization, api_key, raw_key)
    messages.success(request, 'API key created. Copy it now — it will not be shown again.')
    return redirect('customer_organization_api_keys', slug=organization.slug)


@login_required
@require_POST
def add_api_key_allowed_host(request, slug, api_key_id):
    organization = get_accessible_organization(request.user, slug)
    if not can_manage_api_keys(request.user, organization):
        return HttpResponseForbidden('You cannot manage API keys for this organization.')

    api_key = get_object_or_404(ApiKey, pk=api_key_id, organization=organization)
    if not api_key.active:
        messages.error(request, 'Cannot edit allowed hosts on a revoked key.')
        return redirect('customer_organization_api_keys', slug=organization.slug)

    hostnames, host_errors = parse_allowed_hostnames(request.POST.get('hostname', ''))
    if host_errors:
        for error in host_errors:
            messages.error(request, error)
        return redirect('customer_organization_api_keys', slug=organization.slug)
    if not hostnames:
        messages.error(request, 'Enter a hostname to allow.')
        return redirect('customer_organization_api_keys', slug=organization.slug)

    attach_allowed_hosts(api_key, hostnames)
    messages.success(request, 'Updated allowed hosts for %s.' % api_key.name)
    return redirect('customer_organization_api_keys', slug=organization.slug)


@login_required
@require_POST
def remove_api_key_allowed_host(request, slug, api_key_id, host_id):
    organization = get_accessible_organization(request.user, slug)
    if not can_manage_api_keys(request.user, organization):
        return HttpResponseForbidden('You cannot manage API keys for this organization.')

    api_key = get_object_or_404(ApiKey, pk=api_key_id, organization=organization)
    allowed_host = get_object_or_404(
        ApiKeyAllowedHost,
        pk=host_id,
        api_key=api_key,
    )
    allowed_host.delete()
    messages.success(request, 'Removed %s from %s.' % (allowed_host.hostname, api_key.name))
    return redirect('customer_organization_api_keys', slug=organization.slug)


@login_required
@require_POST
def revoke_api_key(request, slug, api_key_id):
    organization = get_accessible_organization(request.user, slug)
    if not can_manage_api_keys(request.user, organization):
        return HttpResponseForbidden('You cannot manage API keys for this organization.')

    api_key = get_object_or_404(ApiKey, pk=api_key_id, organization=organization)
    api_key.revoke(
        actor=request.user,
        request=request,
        reason='Revoked from customer dashboard.',
    )
    messages.success(request, 'Revoked API key %s.' % api_key.name)
    return redirect('customer_organization_api_keys', slug=organization.slug)


@login_required
@require_POST
def rotate_api_key(request, slug, api_key_id):
    organization = get_accessible_organization(request.user, slug)
    if not can_manage_api_keys(request.user, organization):
        return HttpResponseForbidden('You cannot manage API keys for this organization.')

    api_key = get_object_or_404(ApiKey, pk=api_key_id, organization=organization)
    raw_key = api_key.rotate(actor=request.user, request=request)
    store_issued_api_key(request, organization, api_key, raw_key)
    messages.success(request, 'API key rotated. Copy the new key now — it will not be shown again.')
    return redirect('customer_organization_api_keys', slug=organization.slug)


@login_required
@require_POST
def start_billing_checkout(request, slug):
    organization = get_accessible_organization(request.user, slug)
    if not user_can_manage_billing(request.user, organization):
        return HttpResponseForbidden('You cannot manage billing for this organization.')

    plan = Plan.objects.filter(
        code=request.POST.get('plan', '').strip(),
        active=True,
    ).first()
    if plan is None:
        messages.error(request, 'Choose a valid plan.')
        return redirect('customer_organization_detail', slug=organization.slug)

    if plan.is_free:
        try:
            assign_free_subscription(organization, plan)
        except BillingError as error:
            messages.error(request, str(error))
            return redirect('customer_organization_detail', slug=organization.slug)
        messages.success(request, 'Subscribed to the %s plan.' % plan.name)
        return redirect('customer_organization_detail', slug=organization.slug)

    if not is_billing_enabled():
        messages.error(request, 'Online billing is not configured yet.')
        return redirect('customer_organization_detail', slug=organization.slug)

    try:
        session = create_checkout_session(
            organization=organization,
            plan=plan,
            user=request.user,
            success_url=organization_billing_return_url(request, organization),
            cancel_url=organization_billing_return_url(request, organization),
        )
    except BillingError as error:
        messages.error(request, str(error))
        return redirect('customer_organization_detail', slug=organization.slug)

    return redirect(session.url)


@login_required
@require_POST
def open_billing_portal(request, slug):
    organization = get_accessible_organization(request.user, slug)
    if not user_can_manage_billing(request.user, organization):
        return HttpResponseForbidden('You cannot manage billing for this organization.')
    if not is_billing_enabled():
        messages.error(request, 'Online billing is not configured yet.')
        return redirect('customer_organization_detail', slug=organization.slug)

    try:
        session = create_portal_session(
            organization=organization,
            return_url=organization_billing_return_url(request, organization),
        )
    except BillingError as error:
        messages.error(request, str(error))
        return redirect('customer_organization_detail', slug=organization.slug)

    return redirect(session.url)


@login_required
@require_POST
def invite_member(request, slug):
    organization = get_accessible_organization(request.user, slug)
    if not can_manage_members(request.user, organization):
        return HttpResponseForbidden('You cannot manage this organization.')

    email = request.POST.get('email', '').strip()
    role = request.POST.get('role', OrganizationMembership.DEVELOPER)
    if role not in INVITABLE_ROLES:
        messages.error(request, 'Choose a valid non-owner role.')
        return redirect('customer_organization_detail', slug=organization.slug)
    if not email:
        messages.error(request, 'Email is required.')
        return redirect('customer_organization_detail', slug=organization.slug)

    invitation = OrganizationInvitation.issue(
        organization=organization,
        email=email,
        role=role,
        invited_by=request.user,
    )
    AuditLog.record(
        action=AuditLog.ORGANIZATION_INVITED,
        actor=request.user,
        organization=organization,
        target=invitation,
        request=request,
        metadata={'email': invitation.email, 'role': invitation.role},
    )
    send_invitation_email(request, invitation)
    messages.success(request, 'Invited %s.' % invitation.email)
    return redirect('customer_organization_detail', slug=organization.slug)


@login_required
@require_POST
def update_member(request, slug, membership_id):
    organization = get_accessible_organization(request.user, slug)
    if not can_manage_members(request.user, organization):
        return HttpResponseForbidden('You cannot manage this organization.')

    membership = get_object_or_404(
        OrganizationMembership,
        pk=membership_id,
        organization=organization,
    )
    action = request.POST.get('action', 'update')
    if action == 'remove':
        return remove_member(request, organization, membership)

    role = request.POST.get('role', membership.role)
    if role == OrganizationMembership.OWNER:
        messages.error(request, 'Use owner transfer to assign ownership.')
        return redirect('customer_organization_detail', slug=organization.slug)
    if role not in dict(OrganizationMembership.ROLE_CHOICES):
        messages.error(request, 'Choose a valid role.')
        return redirect('customer_organization_detail', slug=organization.slug)
    if membership.role == OrganizationMembership.OWNER:
        messages.error(request, 'Owners can only be changed through owner transfer.')
        return redirect('customer_organization_detail', slug=organization.slug)

    old_role = membership.role
    membership.role = role
    membership.active = request.POST.get('active') == 'on'
    membership.save(update_fields=['role', 'active'])
    AuditLog.record(
        action=AuditLog.ORGANIZATION_MEMBER_UPDATED,
        actor=request.user,
        organization=organization,
        target=membership,
        request=request,
        metadata={
            'old_role': old_role,
            'new_role': membership.role,
            'active': membership.active,
        },
    )
    messages.success(request, 'Updated %s.' % membership.user.email)
    return redirect('customer_organization_detail', slug=organization.slug)


@login_required
@require_POST
def transfer_owner(request, slug):
    organization = get_accessible_organization(request.user, slug)
    if not can_transfer_ownership(request.user, organization):
        return HttpResponseForbidden('Only an active owner can transfer ownership.')

    new_owner = get_object_or_404(
        OrganizationMembership,
        pk=request.POST.get('membership'),
        organization=organization,
        active=True,
    )
    current_owner = get_user_membership(request.user, organization)
    if new_owner == current_owner:
        messages.error(request, 'Choose another active member to receive ownership.')
        return redirect('customer_organization_detail', slug=organization.slug)

    with transaction.atomic():
        old_role = new_owner.role
        current_owner.role = OrganizationMembership.ADMIN
        current_owner.save(update_fields=['role'])
        new_owner.role = OrganizationMembership.OWNER
        new_owner.active = True
        new_owner.save(update_fields=['role', 'active'])

    AuditLog.record(
        action=AuditLog.ORGANIZATION_OWNER_TRANSFERRED,
        actor=request.user,
        organization=organization,
        target=new_owner,
        request=request,
        metadata={
            'previous_owner': current_owner.user.email,
            'new_owner': new_owner.user.email,
            'new_owner_old_role': old_role,
        },
    )
    messages.success(request, 'Transferred ownership to %s.' % new_owner.user.email)
    return redirect('customer_organization_detail', slug=organization.slug)


@login_required
def accept_invitation(request, token):
    invitation = get_object_or_404(
        OrganizationInvitation.objects.select_related('organization'),
        token=token,
    )
    if invitation.accepted_at is not None:
        messages.info(request, 'This invitation has already been accepted.')
        return redirect('customer_dashboard')
    if invitation.is_expired:
        messages.error(request, 'This invitation has expired.')
        return redirect('customer_dashboard')
    if get_user_model().objects.normalize_email(request.user.email) != invitation.email:
        return HttpResponseForbidden('This invitation is for another email address.')

    if request.method == 'POST':
        membership, _created = OrganizationMembership.objects.update_or_create(
            organization=invitation.organization,
            user=request.user,
            defaults={'role': invitation.role, 'active': True},
        )
        invitation.accepted_by = request.user
        invitation.accepted_at = timezone.now()
        invitation.save(update_fields=['accepted_by', 'accepted_at'])
        AuditLog.record(
            action=AuditLog.ORGANIZATION_INVITE_ACCEPTED,
            actor=request.user,
            organization=invitation.organization,
            target=membership,
            request=request,
            metadata={'role': membership.role, 'invitation_id': invitation.pk},
        )
        messages.success(request, 'Joined %s.' % invitation.organization.name)
        return redirect(
            'customer_organization_detail',
            slug=invitation.organization.slug,
        )

    return render(
        request,
        'accounts/invitation_accept.html',
        {'invitation': invitation},
    )


def create_customer_organization(name, user, request):
    base_slug = slugify(name) or 'organization'
    slug = unique_organization_slug(base_slug)
    with transaction.atomic():
        organization = Organization.objects.create(name=name, slug=slug)
        membership = OrganizationMembership.objects.create(
            organization=organization,
            user=user,
            role=OrganizationMembership.OWNER,
        )
        free_plan = get_default_free_plan()
        if free_plan is not None:
            assign_free_subscription(organization, free_plan)
    AuditLog.record(
        action=AuditLog.ORGANIZATION_CREATED,
        actor=user,
        organization=organization,
        target=organization,
        request=request,
        metadata={'owner_membership_id': membership.pk},
    )
    return organization


def unique_organization_slug(base_slug):
    slug = base_slug[:50]
    candidate = slug
    suffix = 2
    while Organization.objects.filter(slug=candidate).exists():
        suffix_text = '-%d' % suffix
        candidate = '%s%s' % (slug[:50 - len(suffix_text)], suffix_text)
        suffix += 1
    return candidate


def get_accessible_organization(user, slug):
    organization = get_object_or_404(Organization, slug=slug, active=True)
    if user.is_staff or user.is_superuser:
        return organization
    if get_user_membership(user, organization) is None:
        raise Http404
    return organization


def get_user_membership(user, organization):
    if not user.is_authenticated:
        return None
    return organization.memberships.filter(user=user, active=True).first()


def can_manage_members(user, organization):
    if user.is_staff or user.is_superuser:
        return True
    membership = get_user_membership(user, organization)
    return membership is not None and membership.role in (
        OrganizationMembership.OWNER,
        OrganizationMembership.ADMIN,
    )


def can_transfer_ownership(user, organization):
    if user.is_staff or user.is_superuser:
        return True
    membership = get_user_membership(user, organization)
    return (
        membership is not None
        and membership.active
        and membership.role == OrganizationMembership.OWNER
    )


def remove_member(request, organization, membership):
    if membership.user == request.user:
        messages.error(request, 'You cannot remove yourself.')
        return redirect('customer_organization_detail', slug=organization.slug)
    if membership.role == OrganizationMembership.OWNER:
        messages.error(request, 'Transfer ownership before removing an owner.')
        return redirect('customer_organization_detail', slug=organization.slug)

    membership.active = False
    membership.save(update_fields=['active'])
    AuditLog.record(
        action=AuditLog.ORGANIZATION_MEMBER_REMOVED,
        actor=request.user,
        organization=organization,
        target=membership,
        request=request,
        metadata={'removed_user': membership.user.email},
    )
    messages.success(request, 'Removed %s.' % membership.user.email)
    return redirect('customer_organization_detail', slug=organization.slug)


def send_invitation_email(request, invitation):
    accept_url = request.build_absolute_uri(
        reverse('customer_accept_invitation', args=[invitation.token])
    )
    send_mail(
        'You have been invited to %s' % invitation.organization.name,
        (
            '%s invited you to join %s on MapIt.\n\nAccept the invitation: %s'
            % (
                invitation.invited_by.email if invitation.invited_by else 'A team member',
                invitation.organization.name,
                accept_url,
            )
        ),
        None,
        [invitation.email],
        fail_silently=False,
    )


def is_billing_enabled():
    return bool(getattr(settings, 'STRIPE_SECRET_KEY', ''))


def organization_billing_return_url(request, organization):
    return request.build_absolute_uri(
        reverse('customer_organization_detail', args=[organization.slug])
    )


def can_manage_api_keys(user, organization):
    if user.is_staff or user.is_superuser:
        return True
    membership = get_user_membership(user, organization)
    return membership is not None and membership.role in MANAGE_API_KEY_ROLES


def get_subscription(organization):
    try:
        return organization.subscription
    except Subscription.DoesNotExist:
        return None


def get_billing_account_for_display(organization):
    try:
        return organization.billing_account
    except BillingAccount.DoesNotExist:
        return None


def build_organization_summary(user, membership):
    organization = membership.organization
    subscription = get_subscription(organization)
    return {
        'organization': organization,
        'membership': membership,
        'subscription': subscription,
        'active_api_key_count': organization.api_keys.filter(active=True).count(),
        'can_manage_billing': user_can_manage_billing(user, organization),
        'can_manage_api_keys': can_manage_api_keys(user, organization),
    }


def build_organization_base_context(request, organization, membership):
    return {
        'organization': organization,
        'membership': membership,
        'can_manage_api_keys': can_manage_api_keys(request.user, organization),
        'can_manage_billing': user_can_manage_billing(request.user, organization),
        'can_manage': can_manage_members(request.user, organization),
    }


def store_issued_api_key(request, organization, api_key, raw_key):
    request.session['issued_api_key'] = {
        'organization_id': organization.pk,
        'name': api_key.name,
        'prefix': api_key.prefix,
        'raw_key': raw_key,
    }


def pop_issued_api_key(request, organization):
    issued_key = request.session.pop('issued_api_key', None)
    if issued_key and issued_key.get('organization_id') == organization.pk:
        return issued_key
    return None


def build_organization_context(request, organization, membership):
    subscription = get_subscription(organization)
    plan = subscription.plan if subscription is not None else None
    context = build_organization_base_context(request, organization, membership)
    context.update(
        {
        'memberships': organization.memberships.select_related('user').order_by(
            'user__email'
        ),
        'pending_invitations': organization.invitations.filter(
            accepted_at__isnull=True,
            expires_at__gt=timezone.now(),
        ).select_related('invited_by'),
        'role_choices': [
            (value, label)
            for value, label in OrganizationMembership.ROLE_CHOICES
            if value != OrganizationMembership.OWNER
        ],
        'can_transfer_owner': can_transfer_ownership(request.user, organization),
        'billing_enabled': is_billing_enabled(),
        'billing_account': get_billing_account_for_display(organization),
        'subscription': subscription,
        'plan': plan,
        'plan_features': plan.features.select_related('product') if plan else [],
        'plan_limits': plan.limits.all() if plan else [],
        'available_plans': Plan.objects.filter(active=True).prefetch_related(
            'features__product',
            'limits',
        ).order_by('-is_popular', 'order', 'code'),
        'recent_usage': organization.api_usage_events.select_related(
            'api_key',
            'product',
        )[:15],
        }
    )
    return context


def pricing(request):
    queryset = Plan.objects.filter(active=True).prefetch_related(
        'features__product',
        'limits',
    ).order_by('order', 'code')
    plan_cards = []
    for plan in queryset:
        cta_label, cta_url = plan.pricing_cta(request.user)
        plan_cards.append({
            'plan': plan,
            'bullets': plan.pricing_bullets(),
            'cta_label': cta_label,
            'cta_url': cta_url,
        })
    return render(request, 'terrafab/pricing.html', {
        'plan_cards': plan_cards,
    })
