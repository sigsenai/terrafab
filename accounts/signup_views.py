from django.contrib import messages
from django.contrib.auth import login
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from accounts.forms import (
    SignupCredentialsForm,
    SignupDetailsForm,
    SignupPlanForm,
    SignupVerifyForm,
)
from accounts.models import Plan, SignupVerification
from accounts.signup_wizard import (
    SIGNUP_VERIFICATION_SESSION_KEY,
    SignupWizardError,
    clear_wizard_session,
    create_verification_request,
    get_wizard_data,
    resend_verification_code,
    set_wizard_data,
    verify_code_and_complete_signup,
)


def _wizard_context(step, **extra):
    context = {
        'wizard_step': step,
        'wizard_total_steps': 3,
    }
    context.update(extra)
    return context


def _get_active_verification(request):
    verification_id = request.session.get(SIGNUP_VERIFICATION_SESSION_KEY)
    if not verification_id:
        return None
    return SignupVerification.objects.filter(pk=verification_id).first()


@require_http_methods(['GET', 'POST'])
def signup_step_credentials(request):
    if request.user.is_authenticated:
        return redirect('customer_dashboard')

    wizard_data = get_wizard_data(request)
    initial = {
        'email': wizard_data.get('email', ''),
    }
    form = SignupCredentialsForm(request.POST or None, initial=initial)

    if request.method == 'POST' and form.is_valid():
        wizard_data.update({
            'email': form.cleaned_data['email'],
            'password': form.cleaned_data['password1'],
        })
        set_wizard_data(request, wizard_data)
        return redirect('signup_wizard_plan')

    return render(
        request,
        'account/signup_wizard/step_credentials.html',
        _wizard_context(1, form=form),
    )


@require_http_methods(['GET', 'POST'])
def signup_step_plan(request):
    if request.user.is_authenticated:
        return redirect('customer_dashboard')

    wizard_data = get_wizard_data(request)
    if not wizard_data.get('email') or not wizard_data.get('password'):
        return redirect('account_signup')

    initial_plan = request.GET.get('plan') or wizard_data.get('plan_code')
    plans = Plan.objects.filter(active=True).order_by('order', 'code')
    form = SignupPlanForm(
        request.POST or None,
        plans=plans,
        initial_plan=initial_plan,
    )

    if request.method == 'POST' and form.is_valid():
        wizard_data['plan_code'] = form.cleaned_data['plan_code']
        set_wizard_data(request, wizard_data)
        return redirect('signup_wizard_details')

    return render(
        request,
        'account/signup_wizard/step_plan.html',
        _wizard_context(2, form=form, plans=plans),
    )


@require_http_methods(['GET', 'POST'])
def signup_step_details(request):
    if request.user.is_authenticated:
        return redirect('customer_dashboard')

    wizard_data = get_wizard_data(request)
    if not wizard_data.get('plan_code'):
        return redirect('signup_wizard_plan')

    form = SignupDetailsForm(request.POST or None)

    if request.method == 'POST' and form.is_valid():
        wizard_data.update({
            'discount_code': form.cleaned_data['discount_code'],
            'organization_name': form.cleaned_data['organization_name'],
            'accepts_marketing': form.cleaned_data['accepts_marketing'],
        })
        set_wizard_data(request, wizard_data)

        try:
            verification = create_verification_request(request, wizard_data)
        except SignupWizardError as error:
            messages.error(request, str(error))
            return render(
                request,
                'account/signup_wizard/step_details.html',
                _wizard_context(3, form=form),
                status=429 if error.retry_after else 400,
            )

        request.session[SIGNUP_VERIFICATION_SESSION_KEY] = verification.pk
        request.session.modified = True
        messages.info(
            request,
            'We sent a 6-digit verification code to %s.' % verification.email,
        )
        return redirect('signup_wizard_verify')

    return render(
        request,
        'account/signup_wizard/step_details.html',
        _wizard_context(3, form=form),
    )


@require_http_methods(['GET', 'POST'])
def signup_verify(request):
    verification = _get_active_verification(request)
    if verification is None:
        messages.error(request, 'Start signup again to receive a new verification code.')
        return redirect('account_signup')

    form = SignupVerifyForm(request.POST or None)

    if request.method == 'POST' and form.is_valid():
        try:
            user, organization, plan = verify_code_and_complete_signup(
                request,
                verification,
                form.cleaned_data['code'],
            )
        except SignupWizardError as error:
            messages.error(request, str(error))
            status = 429 if error.retry_after else 400
            return render(
                request,
                'account/signup_wizard/verify.html',
                {'form': form, 'verification': verification},
                status=status,
            )

        clear_wizard_session(request)
        login(request, user, backend='django.contrib.auth.backends.ModelBackend')
        messages.success(request, 'Your account is ready.')

        if not plan.is_free and plan.stripe_price_id:
            messages.info(
                request,
                'Complete payment to activate your %s subscription.' % plan.name,
            )
            return redirect('customer_organization_detail', slug=organization.slug)

        return redirect('customer_dashboard')

    return render(
        request,
        'account/signup_wizard/verify.html',
        {'form': form, 'verification': verification},
    )


@require_http_methods(['POST'])
def signup_resend_code(request):
    verification = _get_active_verification(request)
    if verification is None:
        messages.error(request, 'Start signup again to receive a new verification code.')
        return redirect('account_signup')

    try:
        resend_verification_code(request, verification)
    except SignupWizardError as error:
        messages.error(request, str(error))
        response = redirect('signup_wizard_verify')
        if error.retry_after:
            response['Retry-After'] = str(error.retry_after)
        return response

    messages.success(request, 'A new verification code has been sent.')
    return redirect('signup_wizard_verify')
