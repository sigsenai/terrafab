from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.core.checks import run_checks
from django.core import mail
from django.core.management import call_command, CommandError
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from accounts.login_security import LoginRateLimitMiddleware, StaffMFARequiredMiddleware
from accounts.middleware import GeoApiAccessMiddleware
from accounts.models import (
    ApiEndpointPattern,
    ApiKey,
    ApiKeyAllowedHost,
    ApiKeyVersionAccess,
    ApiProduct,
    ApiUsageEvent,
    ApiVersion,
    AuditLog,
    BillingAccount,
    ExternalServiceConnection,
    LoginAttempt,
    Organization,
    OrganizationInvitation,
    OrganizationMembership,
    Plan,
    PlanFeature,
    PlanLimit,
    SignupVerification,
    PasswordResetVerification,
    Subscription,
)
from accounts.public_api import PUBLIC_ACCESS_ORGANIZATION_SLUG
from accounts.views import create_customer_organization
from project.middleware import RequestIDMiddleware


class IdentitySeedTest(TestCase):
    def test_global_identity_groups_are_seeded(self):
        platform_admins = Group.objects.get(name='Platform Admins')
        support_users = Group.objects.get(name='Support Users')

        self.assertTrue(
            platform_admins.permissions.filter(
                codename='manage_platform_settings'
            ).exists()
        )
        self.assertTrue(
            support_users.permissions.filter(
                codename='view_support_dashboard'
            ).exists()
        )
        self.assertTrue(Group.objects.filter(name='Organization Owners').exists())
        self.assertTrue(Group.objects.filter(name='Developers').exists())
        self.assertTrue(Group.objects.filter(name='Billing Users').exists())
        self.assertTrue(Group.objects.filter(name='API Consumers').exists())

    def test_default_api_catalog_is_seeded(self):
        endpoint = ApiEndpointPattern.objects.get(
            path_pattern='/v1/search/autocomplete'
        )

        self.assertEqual(endpoint.product.code, 'autocomplete')
        self.assertTrue(ApiVersion.objects.filter(slug='v1').exists())

    def test_api_version_manager_returns_default_current_version(self):
        current_version = ApiVersion.objects.current()

        self.assertIsNotNone(current_version)
        self.assertEqual(current_version.slug, 'v1')
        self.assertTrue(current_version.default)
        self.assertTrue(current_version.active)


class ApiKeyModelTest(TestCase):
    def test_issue_key_returns_raw_key_without_storing_it(self):
        organization = Organization.objects.create(
            name='Acme Maps',
            slug='acme-maps',
        )
        api_key, raw_key = ApiKey.issue_key(
            organization=organization,
            name='Production',
        )

        self.assertTrue(raw_key.startswith(api_key.prefix))
        self.assertNotEqual(api_key.prefix, raw_key)
        self.assertNotEqual(api_key.key_hash, raw_key)
        self.assertEqual(len(api_key.key_hash), 64)
        self.assertTrue(api_key.check_key(raw_key))
        self.assertFalse(api_key.check_key('not-the-key'))
        self.assertEqual(api_key.key_suffix, raw_key[-4:])
        self.assertTrue(api_key.masked_key.endswith(api_key.key_suffix))

    def test_issue_key_records_audit_log(self):
        User = get_user_model()
        actor = User.objects.create_user('admin@example.com')
        organization = Organization.objects.create(
            name='Acme Maps',
            slug='acme-maps',
        )

        api_key, _raw_key = ApiKey.issue_key(
            organization=organization,
            name='Production',
            created_by=actor,
        )

        audit_log = AuditLog.objects.get(action=AuditLog.API_KEY_ISSUED)
        self.assertEqual(audit_log.actor, actor)
        self.assertEqual(audit_log.organization, organization)
        self.assertEqual(audit_log.api_key, api_key)
        self.assertEqual(audit_log.target_model, 'accounts.ApiKey')
        self.assertEqual(audit_log.metadata['prefix'], api_key.prefix)

    def test_rotate_replaces_key_and_records_audit_log(self):
        User = get_user_model()
        actor = User.objects.create_user('admin@example.com')
        organization = Organization.objects.create(
            name='Acme Maps',
            slug='acme-maps',
        )
        api_key, old_raw_key = ApiKey.issue_key(
            organization=organization,
            name='Production',
            created_by=actor,
        )
        old_prefix = api_key.prefix

        new_raw_key = api_key.rotate(actor=actor)

        api_key.refresh_from_db()
        self.assertNotEqual(new_raw_key, old_raw_key)
        self.assertNotEqual(api_key.prefix, old_prefix)
        self.assertFalse(api_key.check_key(old_raw_key))
        self.assertTrue(api_key.check_key(new_raw_key))
        self.assertTrue(api_key.active)
        audit_log = AuditLog.objects.get(action=AuditLog.API_KEY_ROTATED)
        self.assertEqual(audit_log.actor, actor)
        self.assertEqual(audit_log.api_key, api_key)
        self.assertEqual(audit_log.metadata['old_prefix'], old_prefix)
        self.assertEqual(audit_log.metadata['new_prefix'], api_key.prefix)

    def test_revoke_deactivates_key_and_records_audit_log(self):
        User = get_user_model()
        actor = User.objects.create_user('admin@example.com')
        organization = Organization.objects.create(
            name='Acme Maps',
            slug='acme-maps',
        )
        api_key, _raw_key = ApiKey.issue_key(
            organization=organization,
            name='Production',
            created_by=actor,
        )

        api_key.revoke(actor=actor, reason='Customer request.')

        api_key.refresh_from_db()
        self.assertFalse(api_key.active)
        audit_log = AuditLog.objects.get(action=AuditLog.API_KEY_REVOKED)
        self.assertEqual(audit_log.actor, actor)
        self.assertEqual(audit_log.api_key, api_key)
        self.assertTrue(audit_log.metadata['was_active'])
        self.assertEqual(audit_log.metadata['reason'], 'Customer request.')

    def test_membership_role_belongs_to_user_and_organization(self):
        User = get_user_model()
        user = User.objects.create_user('developer@example.com')
        organization = Organization.objects.create(
            name='Acme Maps',
            slug='acme-maps',
        )
        membership = OrganizationMembership.objects.create(
            organization=organization,
            user=user,
            role=OrganizationMembership.DEVELOPER,
        )

        self.assertEqual(membership.organization, organization)
        self.assertEqual(membership.user, user)
        self.assertEqual(membership.role, OrganizationMembership.DEVELOPER)


class PlanModelTest(TestCase):
    def test_only_one_plan_can_be_popular(self):
        starter = Plan.objects.create(code='starter', name='Starter', is_popular=True)
        pro = Plan.objects.create(code='pro', name='Pro', is_popular=True)

        starter.refresh_from_db()
        pro.refresh_from_db()

        self.assertFalse(starter.is_popular)
        self.assertTrue(pro.is_popular)

    def test_clearing_popular_flag_leaves_other_plans_unchanged(self):
        starter = Plan.objects.create(code='starter', name='Starter', is_popular=True)
        pro = Plan.objects.create(code='pro', name='Pro')

        starter.is_popular = False
        starter.save()

        pro.refresh_from_db()
        self.assertFalse(pro.is_popular)


class PricingPageTest(TestCase):
    def setUp(self):
        self.plan = Plan.objects.create(
            code='town',
            name='Town',
            description='Great for busier sites, or bulk boundary lookups.',
            price_usd='113.00',
            is_popular=True,
            order=20,
            stripe_price_id='price_town',
        )
        PlanFeature.objects.create(
            plan=self.plan,
            product=ApiProduct.objects.create(code='mapit', name='MapIt boundaries'),
            description='Max 100,000 calls per month\n**50% off** for charitable users',
        )

    def test_pricing_page_lists_active_plans(self):
        response = self.client.get(reverse('terrafab_pricing'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Town')
        self.assertContains(response, '$113/mo')
        self.assertContains(response, 'Most popular')
        self.assertContains(response, 'Max 100,000 calls per month')
        self.assertContains(response, '**50% off** for charitable users')
        self.assertContains(response, reverse('account_signup'))

    def test_paid_plan_cta_links_to_signup_with_plan_code(self):
        from accounts.plans import plan_pricing_cta

        anonymous = type('User', (), {'is_authenticated': False})()
        label, url = plan_pricing_cta(self.plan, anonymous)
        self.assertEqual(label, 'Sign up')
        self.assertEqual(url, '%s?plan=%s' % (reverse('signup_wizard_plan'), self.plan.code))


class PlanFeatureDescriptionTest(TestCase):
    def test_description_lines_split_on_newlines(self):
        feature = PlanFeature(
            description='Max 50 calls per day\nFree – no signup required\n',
        )
        self.assertEqual(
            feature.description_lines,
            ['Max 50 calls per day', 'Free – no signup required'],
        )

    def test_pricing_bullets_include_all_description_lines(self):
        plan = Plan.objects.create(code='sandbox', name='Sandbox', price_usd='0')
        product = ApiProduct.objects.create(code='mapit', name='MapIt boundaries')
        PlanFeature.objects.create(
            plan=plan,
            product=product,
            description='Max 50 calls per day\nFree – no signup required',
        )

        from accounts.plans import plan_pricing_bullets

        self.assertEqual(
            plan_pricing_bullets(plan),
            ['Max 50 calls per day', 'Free – no signup required'],
        )


class DefaultPlanLimitTest(TestCase):
    def test_plan_feature_creates_default_window_limit(self):
        plan = Plan.objects.create(code='starter', name='Starter')
        product = ApiProduct.objects.get(code='tiles')

        PlanFeature.objects.create(plan=plan, product=product)

        limit = PlanLimit.objects.get(plan=plan, metric=PlanLimit.TILE_REQUESTS)
        self.assertEqual(limit.window_seconds, 180)
        self.assertEqual(limit.limit_per_window, 180)

    def test_summarize_window_limit(self):
        plan = Plan.objects.create(code='starter', name='Starter')
        limit = PlanLimit.objects.create(
            plan=plan,
            metric=PlanLimit.MAPIT_BOUNDARY_REQUESTS,
            window_seconds=180,
            limit_per_window=180,
        )

        from accounts.plans import summarize_plan_limit

        self.assertEqual(
            summarize_plan_limit(limit),
            'Max 180 calls per 3 minutes',
        )


class FreePlanTest(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user('owner@example.com', password='password')
        self.organization = Organization.objects.create(
            name='Acme Maps',
            slug='acme-maps',
        )
        OrganizationMembership.objects.create(
            organization=self.organization,
            user=self.user,
            role=OrganizationMembership.OWNER,
        )
        self.free_plan = Plan.objects.create(
            code='sandbox',
            name='Sandbox',
            price_usd='0',
        )
        self.product = ApiProduct.objects.get(code='tiles')
        PlanFeature.objects.create(plan=self.free_plan, product=self.product)
        PlanLimit.objects.update_or_create(
            plan=self.free_plan,
            metric=PlanLimit.TILE_REQUESTS,
            defaults={
                'limit_per_day': 50,
                'limit_per_window': None,
                'window_seconds': None,
            },
        )
        self.api_version = ApiVersion.objects.get(slug='v1')
        self.endpoint = ApiEndpointPattern.objects.get(
            path_pattern='/v1/tiles/{source}/{z}/{x}/{y}'
        )
        self.client.login(email=self.user.email, password='password')

    def test_display_price_for_free_plan(self):
        self.assertEqual(self.free_plan.display_price, 'Free')

    def test_display_price_for_paid_plan(self):
        plan = Plan.objects.create(code='pro', name='Pro', price_usd='23.50')
        self.assertEqual(plan.display_price, '$23.50/mo')

    def test_assign_free_subscription_via_dashboard_checkout(self):
        response = self.client.post(
            reverse('customer_billing_checkout', args=[self.organization.slug]),
            {'plan': self.free_plan.code},
        )

        self.assertEqual(response.status_code, 302)
        subscription = self.organization.subscription
        self.assertEqual(subscription.plan, self.free_plan)
        self.assertEqual(subscription.status, Subscription.ACTIVE)
        self.assertIsNone(subscription.stripe_subscription_id)

    def test_new_organization_gets_default_free_plan(self):
        organization = create_customer_organization(
            'Beta Corp',
            self.user,
            request=None,
        )

        subscription = organization.subscription
        self.assertEqual(subscription.plan, self.free_plan)
        self.assertEqual(subscription.status, Subscription.ACTIVE)

    @override_settings(MAPIT_REQUIRE_STRIPE_SUBSCRIPTION=True)
    def test_free_subscription_allows_api_access_without_stripe(self):
        assign_free_subscription(self.organization, self.free_plan)
        api_key, raw_key = ApiKey.issue_key(
            organization=self.organization,
            name='Sandbox',
        )
        ApiKeyVersionAccess.objects.create(
            api_key=api_key,
            api_version=self.api_version,
            endpoint=self.endpoint,
        )

        factory = RequestFactory()
        request = factory.get(
            '/v1/tiles/public.planet_osm_roads.way/5/18/16',
            HTTP_AUTHORIZATION='Bearer %s' % raw_key,
        )
        middleware = RequestIDMiddleware(
            GeoApiAccessMiddleware(lambda _request: empty_response())
        )
        response = middleware(request)

        self.assertEqual(response.status_code, 204)


class AllauthConfigTest(TestCase):
    def test_login_and_signup_urls_are_mounted(self):
        self.assertEqual(reverse('account_login'), '/accounts/login/')
        self.assertEqual(reverse('account_signup'), '/accounts/signup/')
        self.assertEqual(reverse('site_login'), '/login/')
        self.assertEqual(reverse('site_signup'), '/signup/')

    def test_auth_pages_render(self):
        login_response = self.client.get(reverse('site_login'), follow=True)
        signup_response = self.client.get(reverse('site_signup'), follow=True)
        self.assertEqual(login_response.status_code, 200)
        self.assertEqual(signup_response.status_code, 200)
        self.assertContains(login_response, 'Sign in')
        self.assertContains(signup_response, 'Create your account')


class SignupWizardTest(TestCase):
    def setUp(self):
        self.free_plan = Plan.objects.create(code='sandbox', name='Sandbox', price_usd='0')
        self.paid_plan = Plan.objects.create(
            code='town',
            name='Town',
            price_usd='23.00',
            stripe_price_id='price_town',
        )

    def _complete_steps_one_and_two(self, email='newuser@example.com'):
        response = self.client.post(
            reverse('account_signup'),
            {
                'email': email,
                'password1': 'Str0ngPassw0rd!',
                'password2': 'Str0ngPassw0rd!',
            },
        )
        self.assertEqual(response.status_code, 302)
        return self.client.post(
            reverse('signup_wizard_plan'),
            {'plan_code': self.free_plan.code},
        )

    @patch('accounts.signup_wizard.send_mail')
    def test_wizard_sends_verification_code_and_completes_signup(self, send_mail):
        self.assertEqual(self._complete_steps_one_and_two().status_code, 302)

        response = self.client.post(
            reverse('signup_wizard_details'),
            {
                'discount_code': 'CHARITY',
                'organization_name': 'Acme Maps',
                'accepts_marketing': 'on',
                'accepts_terms': 'on',
            },
        )
        self.assertEqual(response.status_code, 302)
        send_mail.assert_called_once()
        code = send_mail.call_args[0][1].split(': ')[1].split('\n')[0]

        verify_response = self.client.post(
            reverse('signup_wizard_verify'),
            {'code': code},
        )
        self.assertEqual(verify_response.status_code, 302)

        User = get_user_model()
        user = User.objects.get(email='newuser@example.com')
        self.assertTrue(user.accepts_marketing)
        organization = user.organization_memberships.get().organization
        self.assertEqual(organization.name, 'Acme Maps')
        self.assertEqual(organization.signup_discount_code, 'CHARITY')
        self.assertEqual(organization.subscription.plan, self.free_plan)

    @patch('accounts.signup_wizard.send_mail')
    def test_verification_send_rate_limit_blocks_spam(self, send_mail):
        self._complete_steps_one_and_two(email='spam@example.com')
        for _ in range(3):
            self.client.post(
                reverse('signup_wizard_details'),
                {'accepts_terms': 'on'},
            )
        response = self.client.post(
            reverse('signup_wizard_details'),
            {'accepts_terms': 'on'},
        )
        self.assertEqual(response.status_code, 429)
        self.assertEqual(SignupVerification.objects.filter(email='spam@example.com').count(), 3)


class PasswordResetFlowTest(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(
            'resetuser@example.com',
            password='OldPassw0rd!',
        )

    @patch('accounts.password_reset_flow.send_mail')
    def test_password_reset_sends_code_and_updates_password(self, send_mail):
        response = self.client.post(
            reverse('account_reset_password'),
            {'email': 'resetuser@example.com'},
        )
        self.assertEqual(response.status_code, 302)
        send_mail.assert_called_once()
        code = send_mail.call_args[0][1].split(': ')[1].split('\n')[0]

        verify_response = self.client.post(
            reverse('password_reset_verify'),
            {'code': code},
        )
        self.assertEqual(verify_response.status_code, 302)

        password_response = self.client.post(
            reverse('account_complete_password_reset'),
            {
                'password1': 'NewPassw0rd!',
                'password2': 'NewPassw0rd!',
            },
        )
        self.assertEqual(password_response.status_code, 302)

        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('NewPassw0rd!'))
        verification = PasswordResetVerification.objects.get(email='resetuser@example.com')
        self.assertIsNotNone(verification.completed_at)

    @patch('accounts.password_reset_flow.send_mail')
    def test_password_reset_unknown_email_does_not_send_mail(self, send_mail):
        response = self.client.post(
            reverse('account_reset_password'),
            {'email': 'missing@example.com'},
        )
        self.assertEqual(response.status_code, 302)
        send_mail.assert_not_called()
        self.assertEqual(PasswordResetVerification.objects.count(), 0)

        verify_response = self.client.post(
            reverse('password_reset_verify'),
            {'code': '123456'},
        )
        self.assertEqual(verify_response.status_code, 400)
        send_mail.assert_not_called()

    @patch('accounts.password_reset_flow.send_mail')
    def test_password_reset_send_rate_limit_blocks_spam(self, send_mail):
        for _ in range(3):
            self.client.post(
                reverse('account_reset_password'),
                {'email': 'resetuser@example.com'},
            )
        response = self.client.post(
            reverse('account_reset_password'),
            {'email': 'resetuser@example.com'},
        )
        self.assertEqual(response.status_code, 429)
        self.assertEqual(
            PasswordResetVerification.objects.filter(email='resetuser@example.com').count(),
            3,
        )


class AdminAuditLogTest(TestCase):
    def setUp(self):
        User = get_user_model()
        self.superuser = User.objects.create_user(
            'superuser@example.com',
            password='password',
        )
        self.superuser.is_staff = True
        self.superuser.is_superuser = True
        self.superuser.save()
        self.client.login(email=self.superuser.email, password='password')

    def test_admin_create_records_audit_log(self):
        response = self.client.post(
            reverse('admin:accounts_organization_add'),
            {
                'name': 'Acme Maps',
                'slug': 'acme-maps',
                'active': 'on',
            },
        )

        self.assertEqual(response.status_code, 302)
        organization = Organization.objects.get(slug='acme-maps')
        audit_log = AuditLog.objects.get(
            action=AuditLog.ADMIN_CREATE,
            target_model='accounts.Organization',
            target_pk=str(organization.pk),
        )
        self.assertEqual(audit_log.actor, self.superuser)
        self.assertEqual(audit_log.organization, organization)
        self.assertEqual(
            set(audit_log.metadata['changed_fields']),
            {'name', 'slug'},
        )

    def test_admin_update_records_audit_log(self):
        organization = Organization.objects.create(
            name='Acme Maps',
            slug='acme-maps',
        )

        response = self.client.post(
            reverse('admin:accounts_organization_change', args=[organization.pk]),
            {
                'name': 'Acme Maps Ltd',
                'slug': 'acme-maps',
                'active': 'on',
            },
        )

        self.assertEqual(response.status_code, 302)
        audit_log = AuditLog.objects.get(
            action=AuditLog.ADMIN_UPDATE,
            target_model='accounts.Organization',
            target_pk=str(organization.pk),
        )
        self.assertEqual(audit_log.actor, self.superuser)
        self.assertEqual(audit_log.organization, organization)
        self.assertEqual(audit_log.metadata['changed_fields'], ['name'])

    def test_admin_revoke_api_key_action_records_audit_log(self):
        organization = Organization.objects.create(
            name='Acme Maps',
            slug='acme-maps',
        )
        api_key, _raw_key = ApiKey.issue_key(
            organization=organization,
            name='Production',
            created_by=self.superuser,
        )
        AuditLog.objects.all().delete()

        response = self.client.post(
            reverse('admin:accounts_apikey_changelist'),
            {
                'action': 'revoke_api_keys',
                '_selected_action': [api_key.pk],
            },
        )

        self.assertEqual(response.status_code, 302)
        api_key.refresh_from_db()
        self.assertFalse(api_key.active)
        audit_log = AuditLog.objects.get(action=AuditLog.API_KEY_REVOKED)
        self.assertEqual(audit_log.actor, self.superuser)
        self.assertEqual(audit_log.api_key, api_key)

    def test_admin_rotate_api_key_action_records_audit_log(self):
        organization = Organization.objects.create(
            name='Acme Maps',
            slug='acme-maps',
        )
        api_key, old_raw_key = ApiKey.issue_key(
            organization=organization,
            name='Production',
            created_by=self.superuser,
        )
        AuditLog.objects.all().delete()

        response = self.client.post(
            reverse('admin:accounts_apikey_changelist'),
            {
                'action': 'rotate_api_keys',
                '_selected_action': [api_key.pk],
            },
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        api_key.refresh_from_db()
        self.assertFalse(api_key.check_key(old_raw_key))
        self.assertContains(response, 'Copy these now')
        audit_log = AuditLog.objects.get(action=AuditLog.API_KEY_ROTATED)
        self.assertEqual(audit_log.actor, self.superuser)
        self.assertEqual(audit_log.api_key, api_key)

    def test_admin_set_default_api_version_action_records_audit_log(self):
        current_version = ApiVersion.objects.get(slug='v1')
        api_version = ApiVersion.objects.create(
            slug='v2',
            major=2,
            active=False,
            retired=True,
        )
        AuditLog.objects.all().delete()

        response = self.client.post(
            reverse('admin:accounts_apiversion_changelist'),
            {
                'action': 'set_default_version',
                '_selected_action': [api_version.pk],
            },
        )

        self.assertEqual(response.status_code, 302)
        current_version.refresh_from_db()
        api_version.refresh_from_db()
        self.assertFalse(current_version.default)
        self.assertTrue(api_version.default)
        self.assertTrue(api_version.active)
        self.assertFalse(api_version.retired)
        audit_log = AuditLog.objects.get(action=AuditLog.ADMIN_UPDATE)
        self.assertEqual(audit_log.actor, self.superuser)
        self.assertEqual(audit_log.target_model, 'accounts.ApiVersion')
        self.assertEqual(
            audit_log.metadata['admin_action'],
            'set_default_api_version',
        )

    def test_admin_retire_api_version_action_records_audit_log(self):
        api_version = ApiVersion.objects.get(slug='v1')
        AuditLog.objects.all().delete()

        response = self.client.post(
            reverse('admin:accounts_apiversion_changelist'),
            {
                'action': 'retire_versions',
                '_selected_action': [api_version.pk],
            },
        )

        self.assertEqual(response.status_code, 302)
        api_version.refresh_from_db()
        self.assertFalse(api_version.active)
        self.assertFalse(api_version.default)
        self.assertTrue(api_version.retired)
        audit_log = AuditLog.objects.get(action=AuditLog.ADMIN_UPDATE)
        self.assertEqual(audit_log.actor, self.superuser)
        self.assertEqual(audit_log.target_model, 'accounts.ApiVersion')
        self.assertEqual(audit_log.metadata['admin_action'], 'retire_api_version')
        self.assertIn('retired', audit_log.metadata['changed_fields'])


@override_settings(
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    DEFAULT_FROM_EMAIL='noreply@sigsen.ai',
)
class EmailConfigTest(TestCase):
    def test_django_email_uses_configured_defaults(self):
        mail.send_mail(
            'Welcome',
            'Hello from MapIt',
            None,
            ['customer@example.com'],
        )

        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].from_email, 'noreply@sigsen.ai')


@override_settings(
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    STRIPE_SECRET_KEY='sk_test_123',
    DJSTRIPE_WEBHOOK_SECRET='whsec_test_123',
)
class BillingIntegrationTest(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(
            'owner@example.com',
            password='password',
        )
        self.organization = Organization.objects.create(
            name='Acme Maps',
            slug='acme-maps',
        )
        OrganizationMembership.objects.create(
            organization=self.organization,
            user=self.user,
            role=OrganizationMembership.OWNER,
        )
        self.plan = Plan.objects.create(
            code='pro',
            name='Pro',
            stripe_price_id='price_pro',
        )
        self.client.login(email=self.user.email, password='password')

    @patch('accounts.billing.get_stripe')
    def test_checkout_session_creates_customer_and_returns_url(self, get_stripe):
        get_stripe.return_value = FakeStripe()

        response = self.client.post(
            reverse('billing_checkout'),
            {
                'organization': self.organization.slug,
                'plan': self.plan.code,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()['url'],
            'https://checkout.stripe.test/session',
        )
        billing_account = self.organization.billing_account
        self.assertEqual(billing_account.stripe_customer_id, 'cus_test_123')

    @patch('accounts.billing.get_stripe')
    def test_portal_session_returns_url_for_billing_manager(self, get_stripe):
        get_stripe.return_value = FakeStripe()
        BillingAccount.objects.create(
            organization=self.organization,
            billing_email=self.user.email,
            stripe_customer_id='cus_test_123',
        )

        response = self.client.post(
            reverse('billing_portal'),
            {
                'organization': self.organization.slug,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['url'], 'https://billing.stripe.test/portal')

    def test_subscription_webhook_maps_price_to_local_plan(self):
        BillingAccount.objects.create(
            organization=self.organization,
            billing_email=self.user.email,
            stripe_customer_id='cus_test_123',
        )
        event = {
            'type': 'customer.subscription.updated',
            'data': {
                'object': {
                    'id': 'sub_test_123',
                    'customer': 'cus_test_123',
                    'status': 'active',
                    'current_period_start': 1760000000,
                    'current_period_end': 1762592000,
                    'cancel_at_period_end': False,
                    'items': {
                        'data': [
                            {
                                'price': {
                                    'id': 'price_pro',
                                },
                            },
                        ],
                    },
                },
            },
        }

        handle_stripe_event(event)

        subscription = self.organization.subscription
        self.assertEqual(subscription.plan, self.plan)
        self.assertEqual(subscription.status, Subscription.ACTIVE)
        self.assertEqual(subscription.stripe_subscription_id, 'sub_test_123')

    def test_invoice_payment_failed_marks_subscription_and_sends_email(self):
        BillingAccount.objects.create(
            organization=self.organization,
            billing_email='billing@example.com',
            stripe_customer_id='cus_test_123',
        )
        Subscription.objects.create(
            organization=self.organization,
            plan=self.plan,
            status=Subscription.ACTIVE,
            stripe_subscription_id='sub_test_123',
        )

        handle_stripe_event(
            {
                'type': 'invoice.payment_failed',
                'data': {
                    'object': {
                        'customer': 'cus_test_123',
                        'subscription': 'sub_test_123',
                        'hosted_invoice_url': 'https://stripe.test/invoice',
                    },
                },
            }
        )

        subscription = self.organization.subscription
        subscription.refresh_from_db()
        self.assertEqual(subscription.status, Subscription.PAST_DUE)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['billing@example.com'])

    @patch('accounts.views.handle_stripe_event')
    @patch('accounts.views.construct_webhook_event')
    def test_webhook_endpoint_verifies_and_handles_event(
        self,
        construct_webhook_event,
        handle_event,
    ):
        construct_webhook_event.return_value = {
            'type': 'customer.subscription.updated',
            'data': {'object': {}},
        }

        response = self.client.post(
            reverse('billing_stripe_webhook'),
            data=b'{}',
            content_type='application/json',
            HTTP_STRIPE_SIGNATURE='test-signature',
        )

        self.assertEqual(response.status_code, 204)
        construct_webhook_event.assert_called_once()
        handle_event.assert_called_once()


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class CustomerOperationsTest(TestCase):
    def setUp(self):
        User = get_user_model()
        self.owner = User.objects.create_user('owner@example.com', password='secret')
        self.admin = User.objects.create_user('admin@example.com', password='secret')
        self.viewer = User.objects.create_user('viewer@example.com', password='secret')
        self.invitee = User.objects.create_user('invitee@example.com', password='secret')
        self.organization = Organization.objects.create(
            name='Acme Maps',
            slug='acme-maps',
        )
        self.owner_membership = OrganizationMembership.objects.create(
            organization=self.organization,
            user=self.owner,
            role=OrganizationMembership.OWNER,
        )
        self.admin_membership = OrganizationMembership.objects.create(
            organization=self.organization,
            user=self.admin,
            role=OrganizationMembership.ADMIN,
        )
        self.viewer_membership = OrganizationMembership.objects.create(
            organization=self.organization,
            user=self.viewer,
            role=OrganizationMembership.VIEWER,
        )

    def test_dashboard_creates_organization_with_owner_membership(self):
        self.client.force_login(self.invitee)

        response = self.client.post(
            reverse('customer_dashboard'),
            {'name': 'New Customer'},
        )

        organization = Organization.objects.get(slug='new-customer')
        self.assertRedirects(
            response,
            reverse('customer_organization_detail', args=[organization.slug]),
        )
        membership = OrganizationMembership.objects.get(
            organization=organization,
            user=self.invitee,
        )
        self.assertEqual(membership.role, OrganizationMembership.OWNER)
        self.assertTrue(
            AuditLog.objects.filter(
                action=AuditLog.ORGANIZATION_CREATED,
                organization=organization,
            ).exists()
        )

    def test_owner_invites_member_and_sends_email(self):
        self.client.force_login(self.owner)

        response = self.client.post(
            reverse('customer_invite_member', args=[self.organization.slug]),
            {'email': 'new@example.com', 'role': OrganizationMembership.DEVELOPER},
        )

        self.assertRedirects(
            response,
            reverse('customer_organization_detail', args=[self.organization.slug]),
        )
        invitation = OrganizationInvitation.objects.get(email='new@example.com')
        self.assertEqual(invitation.role, OrganizationMembership.DEVELOPER)
        self.assertEqual(invitation.invited_by, self.owner)
        self.assertEqual(mail.outbox[0].to, ['new@example.com'])
        self.assertIn(invitation.token, mail.outbox[0].body)
        self.assertTrue(
            AuditLog.objects.filter(
                action=AuditLog.ORGANIZATION_INVITED,
                organization=self.organization,
            ).exists()
        )

    def test_invited_user_accepts_invitation(self):
        invitation = OrganizationInvitation.issue(
            organization=self.organization,
            email=self.invitee.email,
            role=OrganizationMembership.BILLING,
            invited_by=self.owner,
        )
        self.client.force_login(self.invitee)

        response = self.client.post(
            reverse('customer_accept_invitation', args=[invitation.token])
        )

        self.assertRedirects(
            response,
            reverse('customer_organization_detail', args=[self.organization.slug]),
        )
        membership = OrganizationMembership.objects.get(
            organization=self.organization,
            user=self.invitee,
        )
        self.assertEqual(membership.role, OrganizationMembership.BILLING)
        invitation.refresh_from_db()
        self.assertEqual(invitation.accepted_by, self.invitee)
        self.assertIsNotNone(invitation.accepted_at)

    def test_admin_updates_member_role(self):
        self.client.force_login(self.admin)

        response = self.client.post(
            reverse(
                'customer_update_member',
                args=[self.organization.slug, self.viewer_membership.pk],
            ),
            {'role': OrganizationMembership.DEVELOPER, 'active': 'on'},
        )

        self.assertRedirects(
            response,
            reverse('customer_organization_detail', args=[self.organization.slug]),
        )
        self.viewer_membership.refresh_from_db()
        self.assertEqual(self.viewer_membership.role, OrganizationMembership.DEVELOPER)

    def test_viewer_cannot_invite_members(self):
        self.client.force_login(self.viewer)

        response = self.client.post(
            reverse('customer_invite_member', args=[self.organization.slug]),
            {'email': 'new@example.com', 'role': OrganizationMembership.DEVELOPER},
        )

        self.assertEqual(response.status_code, 403)

    def test_developer_can_create_api_key(self):
        developer = get_user_model().objects.create_user(
            'developer@example.com',
            password='secret',
        )
        OrganizationMembership.objects.create(
            organization=self.organization,
            user=developer,
            role=OrganizationMembership.DEVELOPER,
        )
        self.client.force_login(developer)

        response = self.client.post(
            reverse('customer_create_api_key', args=[self.organization.slug]),
            {'name': 'Staging'},
        )

        self.assertRedirects(
            response,
            reverse('customer_organization_api_keys', args=[self.organization.slug]),
        )
        api_key = ApiKey.objects.get(organization=self.organization, name='Staging')
        self.assertTrue(api_key.active)
        self.assertEqual(len(api_key.key_suffix), 4)
        self.assertTrue(
            AuditLog.objects.filter(
                action=AuditLog.API_KEY_ISSUED,
                api_key=api_key,
            ).exists()
        )

    def test_owner_can_revoke_api_key(self):
        api_key, _raw_key = ApiKey.issue_key(
            organization=self.organization,
            name='Production',
            created_by=self.owner,
        )
        self.client.force_login(self.owner)

        response = self.client.post(
            reverse('customer_revoke_api_key', args=[self.organization.slug, api_key.pk]),
        )

        self.assertRedirects(
            response,
            reverse('customer_organization_api_keys', args=[self.organization.slug]),
        )
        api_key.refresh_from_db()
        self.assertFalse(api_key.active)
        self.assertIsNotNone(api_key.revoked_at)

    def test_owner_can_view_api_keys_page(self):
        api_key, _raw_key = ApiKey.issue_key(
            organization=self.organization,
            name='Production',
            created_by=self.owner,
            description='Main production key',
        )
        ApiKeyAllowedHost.objects.create(
            api_key=api_key,
            hostname='app.example.com',
        )
        self.client.force_login(self.owner)

        response = self.client.get(
            reverse('customer_organization_api_keys', args=[self.organization.slug]),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'API Keys')
        self.assertContains(response, 'Production')
        self.assertContains(response, api_key.masked_key)
        self.assertContains(response, 'Main production key')
        self.assertContains(response, 'app.example.com')
        self.assertContains(response, 'Allowed hosts')

    def test_owner_can_create_api_key_with_allowed_hosts(self):
        self.client.force_login(self.owner)

        response = self.client.post(
            reverse('customer_create_api_key', args=[self.organization.slug]),
            {
                'name': 'Browser key',
                'allowed_hosts': 'app.example.com\n*.staging.example.com',
            },
        )

        self.assertRedirects(
            response,
            reverse('customer_organization_api_keys', args=[self.organization.slug]),
        )
        api_key = ApiKey.objects.get(organization=self.organization, name='Browser key')
        hostnames = list(
            api_key.allowed_hosts.filter(active=True).values_list('hostname', flat=True)
        )
        self.assertEqual(
            sorted(hostnames),
            ['*.staging.example.com', 'app.example.com'],
        )

    def test_owner_can_add_and_remove_allowed_host(self):
        api_key, _raw_key = ApiKey.issue_key(
            organization=self.organization,
            name='Production',
            created_by=self.owner,
        )
        self.client.force_login(self.owner)

        response = self.client.post(
            reverse(
                'customer_add_api_key_allowed_host',
                args=[self.organization.slug, api_key.pk],
            ),
            {'hostname': 'dashboard.example.com'},
        )
        self.assertRedirects(
            response,
            reverse('customer_organization_api_keys', args=[self.organization.slug]),
        )
        allowed_host = api_key.allowed_hosts.get(hostname='dashboard.example.com')
        self.assertTrue(allowed_host.active)

        response = self.client.post(
            reverse(
                'customer_remove_api_key_allowed_host',
                args=[self.organization.slug, api_key.pk, allowed_host.pk],
            ),
        )
        self.assertRedirects(
            response,
            reverse('customer_organization_api_keys', args=[self.organization.slug]),
        )
        self.assertFalse(api_key.allowed_hosts.filter(pk=allowed_host.pk).exists())

    def test_viewer_cannot_create_api_key(self):
        self.client.force_login(self.viewer)

        response = self.client.post(
            reverse('customer_create_api_key', args=[self.organization.slug]),
            {'name': 'Should fail'},
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(OrganizationInvitation.objects.exists())

    def test_owner_transfers_ownership(self):
        self.client.force_login(self.owner)

        response = self.client.post(
            reverse('customer_transfer_owner', args=[self.organization.slug]),
            {'membership': self.admin_membership.pk},
        )

        self.assertRedirects(
            response,
            reverse('customer_organization_detail', args=[self.organization.slug]),
        )
        self.owner_membership.refresh_from_db()
        self.admin_membership.refresh_from_db()
        self.assertEqual(self.owner_membership.role, OrganizationMembership.ADMIN)
        self.assertEqual(self.admin_membership.role, OrganizationMembership.OWNER)
        self.assertTrue(
            AuditLog.objects.filter(
                action=AuditLog.ORGANIZATION_OWNER_TRANSFERRED,
                organization=self.organization,
            ).exists()
        )


class PlatformConnectionsTest(TestCase):
    def setUp(self):
        User = get_user_model()
        self.platform_admin = User.objects.create_user(
            'platform-admin@example.com',
            password='secret',
            is_staff=True,
        )
        self.support_user = User.objects.create_user(
            'support@example.com',
            password='secret',
            is_staff=True,
        )
        self.staff_user = User.objects.create_user(
            'staff@example.com',
            password='secret',
            is_staff=True,
        )
        self.customer_user = User.objects.create_user(
            'customer@example.com',
            password='secret',
        )

        platform_admins = Group.objects.get(name='Platform Admins')
        platform_admins.user_set.add(self.platform_admin)
        support_users = Group.objects.get(name='Support Users')
        support_users.user_set.add(self.support_user)

    def test_platform_admin_can_view_connections(self):
        self.client.force_login(self.platform_admin)

        response = self.client.get(reverse('platform_connections'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Pelias server')
        self.assertContains(response, 'Martin server')

    def test_platform_admin_can_save_pelias_connection(self):
        self.client.force_login(self.platform_admin)

        response = self.client.post(
            reverse('platform_connections'),
            {
                'service': 'pelias',
                'action': 'save',
                'enabled': 'on',
                'base_url': 'https://pelias.example.com',
                'timeout_seconds': '20',
                'notes': 'Primary search cluster',
            },
        )

        self.assertRedirects(response, reverse('platform_connections'))
        connection = ExternalServiceConnection.objects.get(service='pelias')
        self.assertTrue(connection.enabled)
        self.assertEqual(connection.base_url, 'https://pelias.example.com')
        self.assertEqual(connection.timeout_seconds, 20)
        self.assertEqual(connection.updated_by, self.platform_admin)

    def test_support_user_can_view_but_not_save_connections(self):
        self.client.force_login(self.support_user)

        response = self.client.get(reverse('platform_connections'))
        self.assertEqual(response.status_code, 200)

        response = self.client.post(
            reverse('platform_connections'),
            {
                'service': 'martin',
                'action': 'save',
                'enabled': 'on',
                'base_url': 'https://martin.example.com',
                'public_prefix': '/martin',
                'default_tile_source': 'public.layer',
                'max_zoom': '16',
                'timeout_seconds': '15',
            },
        )
        self.assertEqual(response.status_code, 403)

    def test_staff_without_platform_access_cannot_view_connections(self):
        self.client.force_login(self.staff_user)

        response = self.client.get(reverse('platform_connections'))

        self.assertEqual(response.status_code, 403)

    def test_customer_cannot_view_connections(self):
        self.client.force_login(self.customer_user)

        response = self.client.get(reverse('platform_connections'))

        self.assertEqual(response.status_code, 403)


class StaffDashboardTest(TestCase):
    def setUp(self):
        User = get_user_model()
        self.staff_user = User.objects.create_user(
            'staff@example.com',
            password='secret',
            is_staff=True,
        )
        self.customer_user = User.objects.create_user(
            'customer@example.com',
            password='secret',
        )

    def test_staff_can_access_platform_dashboard(self):
        self.client.force_login(self.staff_user)

        response = self.client.get(reverse('staff_dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Platform admin')
        self.assertContains(response, 'Django database admin')
        self.assertContains(response, reverse('admin:index'))

    def test_customer_cannot_access_platform_dashboard(self):
        self.client.force_login(self.customer_user)

        response = self.client.get(reverse('staff_dashboard'))

        self.assertEqual(response.status_code, 403)


class FakeStripe:
    class Customer:
        @staticmethod
        def create(**kwargs):
            return SimpleNamespace(id='cus_test_123')

    class checkout:
        class Session:
            @staticmethod
            def create(**kwargs):
                return SimpleNamespace(
                    id='cs_test_123',
                    url='https://checkout.stripe.test/session',
                )

    class billing_portal:
        class Session:
            @staticmethod
            def create(**kwargs):
                return SimpleNamespace(
                    id='bps_test_123',
                    url='https://billing.stripe.test/portal',
                )


class ProductionSecurityCheckTest(SimpleTestCase):
    @override_settings(MAPIT_PRODUCTION=False)
    def test_checks_do_not_run_outside_production_mode(self):
        errors = run_checks()

        self.assertFalse(
            [error for error in errors if error.id.startswith('accounts.E')]
        )

    @override_settings(
        MAPIT_PRODUCTION=True,
        DEBUG=True,
        SECRET_KEY='change-me-in-coolify',
        ALLOWED_HOSTS=['*'],
        SESSION_COOKIE_SECURE=False,
        CSRF_COOKIE_SECURE=False,
        SECURE_SSL_REDIRECT=False,
        SECURE_HSTS_SECONDS=0,
        ACCOUNT_EMAIL_VERIFICATION='optional',
        EMAIL_DELIVERY='console',
        ACCOUNT_LOGIN_RATE_LIMIT_ENABLED=False,
        STAFF_MFA_REQUIRED=False,
    )
    def test_insecure_production_settings_are_errors(self):
        errors = run_checks()

        self.assertEqual(
            {error.id for error in errors if error.id.startswith('accounts.E')},
            {
                'accounts.E001',
                'accounts.E002',
                'accounts.E003',
                'accounts.E004',
                'accounts.E005',
                'accounts.E006',
                'accounts.E007',
                'accounts.E008',
                'accounts.E009',
                'accounts.E015',
                'accounts.E016',
            },
        )

    @override_settings(
        MAPIT_PRODUCTION=True,
        DEBUG=False,
        SECRET_KEY='not-a-real-secret-but-long-enough-for-this-test',
        ALLOWED_HOSTS=['api.example.com'],
        SESSION_COOKIE_SECURE=True,
        CSRF_COOKIE_SECURE=True,
        SECURE_SSL_REDIRECT=True,
        SECURE_HSTS_SECONDS=31536000,
        ACCOUNT_EMAIL_VERIFICATION='mandatory',
        EMAIL_DELIVERY='live',
        ACCOUNT_LOGIN_RATE_LIMIT_ENABLED=True,
        STAFF_MFA_REQUIRED=True,
    )
    def test_hardened_production_settings_pass(self):
        errors = run_checks()

        self.assertFalse(
            [error for error in errors if error.id.startswith('accounts.E')]
        )

    @override_settings(
        MAPIT_PRODUCTION=True,
        DEBUG=False,
        SECRET_KEY='not-a-real-secret-but-long-enough-for-this-test',
        ALLOWED_HOSTS=['api.example.com'],
        SESSION_COOKIE_SECURE=True,
        CSRF_COOKIE_SECURE=True,
        SECURE_SSL_REDIRECT=True,
        SECURE_HSTS_SECONDS=31536000,
        ACCOUNT_EMAIL_VERIFICATION='mandatory',
        EMAIL_DELIVERY='live',
        ACCOUNT_LOGIN_RATE_LIMIT_ENABLED=True,
        STAFF_MFA_REQUIRED=True,
        MAPIT_REQUIRE_STRIPE_SUBSCRIPTION=True,
        DJSTRIPE_ENABLED=False,
        STRIPE_LIVE_MODE=False,
        STRIPE_SECRET_KEY='',
        STRIPE_PUBLISHABLE_KEY='',
        DJSTRIPE_WEBHOOK_SECRET='',
    )
    def test_stripe_subscription_requirement_is_checked(self):
        errors = run_checks()

        self.assertEqual(
            {error.id for error in errors if error.id.startswith('accounts.E')},
            {
                'accounts.E010',
                'accounts.E011',
                'accounts.E012',
                'accounts.E013',
                'accounts.E014',
            },
        )

    @override_settings(
        MAPIT_PRODUCTION=True,
        DEBUG=False,
        SECRET_KEY='not-a-real-secret-but-long-enough-for-this-test',
        ALLOWED_HOSTS=['api.example.com'],
        SESSION_COOKIE_SECURE=True,
        CSRF_COOKIE_SECURE=True,
        SECURE_SSL_REDIRECT=True,
        SECURE_HSTS_SECONDS=31536000,
        ACCOUNT_EMAIL_VERIFICATION='mandatory',
        EMAIL_DELIVERY='live',
        ACCOUNT_LOGIN_RATE_LIMIT_ENABLED=True,
        STAFF_MFA_REQUIRED=True,
        MAPIT_REQUIRE_STRIPE_SUBSCRIPTION=True,
        DJSTRIPE_ENABLED=True,
        STRIPE_LIVE_MODE=True,
        STRIPE_SECRET_KEY='sk_live_test',
        STRIPE_PUBLISHABLE_KEY='pk_live_test',
        DJSTRIPE_WEBHOOK_SECRET='whsec_live_test',
    )
    def test_stripe_subscription_requirement_can_pass(self):
        errors = run_checks()

        self.assertFalse(
            [error for error in errors if error.id.startswith('accounts.E')]
        )


@override_settings(
    ACCOUNT_LOGIN_RATE_LIMIT_ENABLED=True,
    ACCOUNT_LOGIN_RATE_LIMIT_FAILURE_LIMIT=2,
    ACCOUNT_LOGIN_RATE_LIMIT_WINDOW_SECONDS=900,
    ACCOUNT_LOGIN_RATE_LIMIT_BLOCK_SECONDS=60,
)
class LoginRateLimitTest(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.user = get_user_model().objects.create_user(
            'locked@example.com',
            password='secret',
        )

    def test_failed_logins_are_blocked_with_retry_after(self):
        request = self.login_request()
        user_login_failed.send(
            sender=get_user_model(),
            credentials={'login': self.user.email},
            request=request,
        )
        user_login_failed.send(
            sender=get_user_model(),
            credentials={'login': self.user.email},
            request=request,
        )

        response = LoginRateLimitMiddleware(lambda _request: empty_response())(
            self.login_request()
        )

        self.assertEqual(response.status_code, 429)
        retry_after = int(response['Retry-After'])
        self.assertGreaterEqual(retry_after, 1)
        self.assertLessEqual(retry_after, 60)
        self.assertEqual(LoginAttempt.objects.count(), 2)

    def test_successful_login_clears_failed_attempts(self):
        request = self.login_request()
        user_login_failed.send(
            sender=get_user_model(),
            credentials={'login': self.user.email},
            request=request,
        )

        user_logged_in.send(
            sender=get_user_model(),
            request=request,
            user=self.user,
        )

        response = LoginRateLimitMiddleware(lambda _request: empty_response())(
            self.login_request()
        )
        self.assertEqual(response.status_code, 204)
        self.assertFalse(LoginAttempt.objects.exists())

    def login_request(self):
        return self.factory.post(
            '/accounts/login/',
            {'login': self.user.email, 'password': 'bad-password'},
            REMOTE_ADDR='203.0.113.10',
        )


@override_settings(STAFF_MFA_REQUIRED=True)
class StaffMFARequiredMiddlewareTest(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.staff_user = get_user_model().objects.create_user(
            'staff@example.com',
            password='secret',
            is_staff=True,
        )
        self.customer_user = get_user_model().objects.create_user(
            'customer@example.com',
            password='secret',
        )

    def test_staff_without_mfa_is_redirected_to_totp_setup(self):
        request = self.factory.get('/admin/')
        request.user = self.staff_user

        response = StaffMFARequiredMiddleware(lambda _request: empty_response())(
            request
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], reverse('mfa_activate_totp'))

    @patch('allauth.mfa.utils.is_mfa_enabled', return_value=True)
    def test_staff_with_mfa_is_allowed(self, is_mfa_enabled):
        request = self.factory.get('/admin/')
        request.user = self.staff_user

        response = StaffMFARequiredMiddleware(lambda _request: empty_response())(
            request
        )

        self.assertEqual(response.status_code, 204)
        is_mfa_enabled.assert_called_once()

    def test_customer_without_mfa_is_allowed(self):
        request = self.factory.get('/dashboard/')
        request.user = self.customer_user

        response = StaffMFARequiredMiddleware(lambda _request: empty_response())(
            request
        )

        self.assertEqual(response.status_code, 204)


@override_settings(MAPIT_API_ACCESS_ENABLED=True)
class GeoApiAccessMiddlewareTest(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.organization = Organization.objects.create(
            name='Acme Maps',
            slug='acme-maps',
        )
        self.plan = Plan.objects.create(code='pro', name='Pro', price_usd='23.00')
        self.product = self._product('tiles')
        PlanFeature.objects.create(plan=self.plan, product=self.product)
        PlanLimit.objects.update_or_create(
            plan=self.plan,
            metric=PlanLimit.TILE_REQUESTS,
            defaults={
                'limit_per_minute': 2,
                'limit_per_window': None,
                'window_seconds': None,
            },
        )
        Subscription.objects.create(
            organization=self.organization,
            plan=self.plan,
            status=Subscription.ACTIVE,
        )
        self.api_version = ApiVersion.objects.get(slug='v1')
        self.endpoint = ApiEndpointPattern.objects.get(
            path_pattern='/v1/tiles/{source}/{z}/{x}/{y}'
        )
        self.api_key, self.raw_key = ApiKey.issue_key(
            organization=self.organization,
            name='Production',
        )
        ApiKeyVersionAccess.objects.create(
            api_key=self.api_key,
            api_version=self.api_version,
            endpoint=self.endpoint,
        )

    def test_allows_authorized_api_key_request(self):
        response = self.middleware_response(
            '/v1/tiles/public.planet_osm_roads.way/5/18/16',
            raw_key=self.raw_key,
        )

        self.assertEqual(response.status_code, 204)
        self.assertEqual(response['X-API-Version'], 'v1')
        self.assertTrue(response['X-Request-ID'])

    def test_records_generated_request_id_on_usage_event(self):
        response = self.middleware_response(
            '/v1/tiles/public.planet_osm_roads.way/5/18/16',
            raw_key=self.raw_key,
        )

        usage_event = ApiUsageEvent.objects.get()
        self.assertEqual(usage_event.request_id, response['X-Request-ID'])

    def test_records_client_request_id_on_usage_event(self):
        response = self.middleware_response(
            '/v1/tiles/public.planet_osm_roads.way/5/18/16',
            raw_key=self.raw_key,
            request_id='client-request-123',
        )

        usage_event = ApiUsageEvent.objects.get()
        self.assertEqual(response['X-Request-ID'], 'client-request-123')
        self.assertEqual(usage_event.request_id, 'client-request-123')

    def test_allows_api_prefix_versioned_request(self):
        response = self.middleware_response(
            '/api/v1/tiles/public.planet_osm_roads.way/5/18/16',
            raw_key=self.raw_key,
        )

        self.assertEqual(response.status_code, 204)

    def test_versioned_billing_paths_skip_api_key_middleware(self):
        middleware = GeoApiAccessMiddleware(lambda _request: empty_response())

        self.assertFalse(middleware.is_protected_path('/v1/billing/checkout/'))
        self.assertFalse(middleware.is_protected_path('/api/v1/billing/portal/'))

    def test_unversioned_legacy_api_uses_current_version(self):
        endpoint = ApiEndpointPattern.objects.get(path_pattern='/areas/{selector}')
        PlanFeature.objects.create(
            plan=self.plan,
            product=endpoint.product,
        )
        ApiKeyVersionAccess.objects.create(
            api_key=self.api_key,
            api_version=self.api_version,
            endpoint=endpoint,
        )

        response = self.middleware_response('/areas/123', raw_key=self.raw_key)

        self.assertEqual(response.status_code, 204)

    def test_api_prefix_legacy_path_uses_explicit_version(self):
        endpoint = ApiEndpointPattern.objects.get(path_pattern='/areas/{selector}')
        PlanFeature.objects.create(
            plan=self.plan,
            product=endpoint.product,
        )
        ApiKeyVersionAccess.objects.create(
            api_key=self.api_key,
            api_version=self.api_version,
            endpoint=endpoint,
        )

        response = self.middleware_response('/api/v1/areas/123', raw_key=self.raw_key)

        self.assertEqual(response.status_code, 204)

    def test_rejects_retired_api_version(self):
        self.api_version.retired = True
        self.api_version.save(update_fields=['retired'])

        response = self.middleware_response(
            '/v1/tiles/public.planet_osm_roads.way/5/18/16',
            raw_key=self.raw_key,
        )

        self.assertEqual(response.status_code, 404)

    def test_deprecated_api_version_adds_response_headers(self):
        self.api_version.deprecated = True
        self.api_version.save(update_fields=['deprecated'])

        response = self.middleware_response(
            '/v1/tiles/public.planet_osm_roads.way/5/18/16',
            raw_key=self.raw_key,
        )

        self.assertEqual(response.status_code, 204)
        self.assertEqual(response['Deprecation'], 'true')
        self.assertEqual(response['X-API-Version-Deprecated'], 'true')

    def test_rejects_internal_admin_endpoint_even_with_valid_key(self):
        response = self.middleware_response(
            '/v1/admin/audit-logs',
            raw_key=self.raw_key,
        )

        self.assertEqual(response.status_code, 403)
        self.assertIn(b'Endpoint is not available', response.content)

    @override_settings(MAPIT_ANONYMOUS_API_ACCESS_ENABLED=False)
    def test_rejects_missing_key(self):
        response = self.middleware_response(
            '/v1/tiles/public.planet_osm_roads.way/5/18/16'
        )

        self.assertEqual(response.status_code, 401)

    def test_rejects_unapproved_origin(self):
        ApiKeyAllowedHost.objects.create(
            api_key=self.api_key,
            hostname='allowed.example.com',
        )

        response = self.middleware_response(
            '/v1/tiles/public.planet_osm_roads.way/5/18/16',
            raw_key=self.raw_key,
            origin='https://blocked.example.com',
        )

        self.assertEqual(response.status_code, 403)

    def test_allows_zoom_at_key_max_zoom(self):
        ApiKeyVersionAccess.objects.filter(
            api_key=self.api_key,
            api_version=self.api_version,
            endpoint=self.endpoint,
        ).update(max_zoom=5)

        response = self.middleware_response(
            '/v1/tiles/public.planet_osm_roads.way/5/18/16',
            raw_key=self.raw_key,
        )

        self.assertEqual(response.status_code, 204)

    def test_rejects_zoom_above_key_max_zoom(self):
        ApiKeyVersionAccess.objects.filter(
            api_key=self.api_key,
            api_version=self.api_version,
            endpoint=self.endpoint,
        ).update(max_zoom=4)

        response = self.middleware_response(
            '/v1/tiles/public.planet_osm_roads.way/5/18/16',
            raw_key=self.raw_key,
        )

        self.assertEqual(response.status_code, 403)
        self.assertIn(b'API key cannot access this zoom level', response.content)

    def test_rejects_after_rate_limit(self):
        self.middleware_response(
            '/v1/tiles/public.planet_osm_roads.way/5/18/16',
            raw_key=self.raw_key,
        )
        self.middleware_response(
            '/v1/tiles/public.planet_osm_roads.way/5/18/16',
            raw_key=self.raw_key,
        )

        response = self.middleware_response(
            '/v1/tiles/public.planet_osm_roads.way/5/18/16',
            raw_key=self.raw_key,
        )

        self.assertEqual(response.status_code, 429)
        retry_after = int(response['Retry-After'])
        self.assertGreaterEqual(retry_after, 1)
        self.assertLessEqual(retry_after, 60)

    def test_rejects_after_rolling_window_rate_limit(self):
        PlanLimit.objects.update_or_create(
            plan=self.plan,
            metric=PlanLimit.TILE_REQUESTS,
            defaults={
                'limit_per_window': 2,
                'window_seconds': 180,
                'limit_per_minute': None,
            },
        )

        self.middleware_response(
            '/v1/tiles/public.planet_osm_roads.way/5/18/16',
            raw_key=self.raw_key,
        )
        self.middleware_response(
            '/v1/tiles/public.planet_osm_roads.way/5/18/16',
            raw_key=self.raw_key,
        )

        response = self.middleware_response(
            '/v1/tiles/public.planet_osm_roads.way/5/18/16',
            raw_key=self.raw_key,
        )

        self.assertEqual(response.status_code, 429)
        retry_after = int(response['Retry-After'])
        self.assertGreaterEqual(retry_after, 1)
        self.assertLessEqual(retry_after, 180)

    @override_settings(MAPIT_REQUIRE_STRIPE_SUBSCRIPTION=True)
    def test_rejects_manual_subscription_when_stripe_required(self):
        response = self.middleware_response(
            '/v1/tiles/public.planet_osm_roads.way/5/18/16',
            raw_key=self.raw_key,
        )

        self.assertEqual(response.status_code, 403)
        self.assertIn(b'Active subscription required', response.content)

    @override_settings(MAPIT_REQUIRE_STRIPE_SUBSCRIPTION=True)
    def test_allows_stripe_backed_subscription_when_required(self):
        subscription = self.organization.subscription
        subscription.stripe_subscription_id = 'sub_test_123'
        subscription.save(update_fields=['stripe_subscription_id'])

        response = self.middleware_response(
            '/v1/tiles/public.planet_osm_roads.way/5/18/16',
            raw_key=self.raw_key,
        )

        self.assertEqual(response.status_code, 204)

    def middleware_response(self, path, raw_key=None, origin=None, request_id=None):
        headers = {}
        if raw_key:
            headers['HTTP_AUTHORIZATION'] = 'Bearer %s' % raw_key
        if origin:
            headers['HTTP_ORIGIN'] = origin
        if request_id:
            headers['HTTP_X_REQUEST_ID'] = request_id

        request = self.factory.get(path, **headers)
        middleware = RequestIDMiddleware(
            GeoApiAccessMiddleware(lambda _request: empty_response())
        )
        return middleware(request)

    def _product(self, code):
        from accounts.models import ApiProduct

        return ApiProduct.objects.get(code=code)


@override_settings(MAPIT_API_ACCESS_ENABLED=True)
class AnonymousApiAccessTest(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.free_plan = Plan.objects.create(
            code='sandbox',
            name='Sandbox',
            price_usd='0',
            order=1,
        )
        product = ApiProduct.objects.get(code='mapit_boundaries')
        PlanFeature.objects.create(plan=self.free_plan, product=product)

    def test_allows_anonymous_legacy_postcode_request(self):
        response = self.middleware_response('/postcode/SW1A1AA')

        self.assertEqual(response.status_code, 204)

    def test_post_form_submission_skips_api_access_middleware(self):
        request = self.factory.post('/postcode/', {'pc': 'SW1A 1AA'}, REMOTE_ADDR='203.0.113.10')
        middleware = RequestIDMiddleware(
            GeoApiAccessMiddleware(lambda _request: empty_response())
        )

        response = middleware(request)

        self.assertEqual(response.status_code, 204)
        self.assertFalse(ApiUsageEvent.objects.exists())

    def test_logs_anonymous_api_usage(self):
        self.middleware_response('/postcode/SW1A1AA')

        event = ApiUsageEvent.objects.get()
        self.assertIsNone(event.api_key)
        organization = Organization.objects.get(slug=PUBLIC_ACCESS_ORGANIZATION_SLUG)
        self.assertEqual(event.organization, organization)
        self.assertEqual(event.metric, PlanLimit.MAPIT_BOUNDARY_REQUESTS)
        self.assertEqual(event.path, '/postcode/SW1A1AA')

    @override_settings(MAPIT_ANONYMOUS_API_ACCESS_ENABLED=False)
    def test_rejects_anonymous_when_disabled(self):
        response = self.middleware_response('/postcode/SW1A1AA')

        self.assertEqual(response.status_code, 401)
        self.assertIn(b'Missing API key', response.content)

    def test_anonymous_rate_limit_applies_under_free_plan(self):
        PlanLimit.objects.update_or_create(
            plan=self.free_plan,
            metric=PlanLimit.MAPIT_BOUNDARY_REQUESTS,
            defaults={
                'limit_per_window': 1,
                'window_seconds': 180,
                'limit_per_minute': None,
            },
        )

        self.assertEqual(self.middleware_response('/postcode/SW1A1AA').status_code, 204)
        response = self.middleware_response('/postcode/SW1A2AA')

        self.assertEqual(response.status_code, 429)
        self.assertIn(b'Usage limit reached', response.content)

    def middleware_response(self, path):
        request = self.factory.get(path, REMOTE_ADDR='203.0.113.10')
        middleware = RequestIDMiddleware(
            GeoApiAccessMiddleware(lambda _request: empty_response())
        )
        return middleware(request)


def empty_response():
    from django.http import HttpResponse

    return HttpResponse(status=204)


class ProductionSmokeCheckCommandTest(TestCase):
    @override_settings(
        MAPIT_PRODUCTION=True,
        DEBUG=False,
        SECRET_KEY='not-a-real-secret-but-long-enough-for-this-test',
        ALLOWED_HOSTS=['testserver'],
        SESSION_COOKIE_SECURE=True,
        CSRF_COOKIE_SECURE=True,
        SECURE_SSL_REDIRECT=True,
        SECURE_HSTS_SECONDS=31536000,
        ACCOUNT_EMAIL_VERIFICATION='mandatory',
        EMAIL_DELIVERY='live',
        STAFF_MFA_REQUIRED=True,
        MAPIT_REQUIRE_STRIPE_SUBSCRIPTION=False,
    )
    def test_smoke_check_passes_with_safe_settings(self):
        stdout = StringIO()

        call_command('production_smoke_check', stdout=stdout)

        self.assertIn('Production smoke check passed.', stdout.getvalue())

    @override_settings(
        MAPIT_PRODUCTION=True,
        DEBUG=False,
        SECRET_KEY='not-a-real-secret-but-long-enough-for-this-test',
        ALLOWED_HOSTS=['testserver'],
        SESSION_COOKIE_SECURE=True,
        CSRF_COOKIE_SECURE=True,
        SECURE_SSL_REDIRECT=True,
        SECURE_HSTS_SECONDS=31536000,
        ACCOUNT_EMAIL_VERIFICATION='mandatory',
        EMAIL_DELIVERY='live',
        STAFF_MFA_REQUIRED=True,
        MAPIT_REQUIRE_STRIPE_SUBSCRIPTION=True,
        DJSTRIPE_ENABLED=True,
        STRIPE_LIVE_MODE=True,
        STRIPE_SECRET_KEY='sk_live_test',
        STRIPE_PUBLISHABLE_KEY='pk_live_test',
        DJSTRIPE_WEBHOOK_SECRET='whsec_live_test',
    )
    def test_smoke_check_requires_stripe_mapped_launch_plan(self):
        with self.assertRaises(CommandError) as error:
            call_command('production_smoke_check')

        self.assertIn(
            'No active Stripe-mapped launch plans are configured.',
            str(error.exception),
        )
