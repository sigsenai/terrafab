from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from accounts.forms import (
    PasswordResetPasswordForm,
    PasswordResetRequestForm,
    SignupVerifyForm,
)
from accounts.models import PasswordResetVerification
from accounts.password_reset_flow import (
    PASSWORD_RESET_EMAIL_SESSION_KEY,
    PASSWORD_RESET_VERIFICATION_SESSION_KEY,
    PasswordResetError,
    clear_password_reset_session,
    complete_password_reset,
    create_password_reset_request,
    record_unknown_email_attempt,
    resend_verification_code,
    verify_code,
)


def _wizard_context(step, **extra):
    context = {
        'wizard_step': step,
        'wizard_total_steps': 3,
    }
    context.update(extra)
    return context


def _get_active_verification(request):
    verification_id = request.session.get(PASSWORD_RESET_VERIFICATION_SESSION_KEY)
    if not verification_id:
        return None
    return PasswordResetVerification.objects.filter(pk=verification_id).first()


def _get_display_email(request, verification=None):
    if verification is not None:
        return verification.email
    return request.session.get(PASSWORD_RESET_EMAIL_SESSION_KEY, '')


@require_http_methods(['GET', 'POST'])
def password_reset_request(request):
    if request.user.is_authenticated:
        return redirect('customer_dashboard')

    form = PasswordResetRequestForm(request.POST or None)

    if request.method == 'POST' and form.is_valid():
        try:
            verification = create_password_reset_request(
                request,
                form.cleaned_data['email'],
            )
        except PasswordResetError as error:
            messages.error(request, str(error))
            return render(
                request,
                'account/password_reset_wizard/request.html',
                _wizard_context(1, form=form),
                status=429 if error.retry_after else 400,
            )

        if verification is not None:
            request.session[PASSWORD_RESET_VERIFICATION_SESSION_KEY] = verification.pk
            request.session.modified = True

        messages.info(
            request,
            'If an account exists for that email, we sent a 6-digit verification code.',
        )
        return redirect('password_reset_verify')

    return render(
        request,
        'account/password_reset_wizard/request.html',
        _wizard_context(1, form=form),
    )


@require_http_methods(['GET', 'POST'])
def password_reset_verify(request):
    if request.user.is_authenticated:
        return redirect('customer_dashboard')

    verification = _get_active_verification(request)
    display_email = _get_display_email(request, verification)
    if not display_email:
        messages.error(request, 'Enter your email to receive a password reset code.')
        return redirect('account_reset_password')

    form = SignupVerifyForm(request.POST or None)

    if request.method == 'POST' and form.is_valid():
        if verification is None:
            try:
                record_unknown_email_attempt(request)
            except PasswordResetError as error:
                messages.error(request, str(error))
                return render(
                    request,
                    'account/password_reset_wizard/verify.html',
                    _wizard_context(2, form=form, email=display_email),
                    status=400,
                )
        else:
            try:
                verify_code(request, verification, form.cleaned_data['code'])
            except PasswordResetError as error:
                messages.error(request, str(error))
                status = 429 if error.retry_after else 400
                return render(
                    request,
                    'account/password_reset_wizard/verify.html',
                    _wizard_context(2, form=form, email=display_email),
                    status=status,
                )

        return redirect('account_complete_password_reset')

    return render(
        request,
        'account/password_reset_wizard/verify.html',
        _wizard_context(2, form=form, email=display_email),
    )


@require_http_methods(['GET', 'POST'])
def password_reset_set_password(request):
    if request.user.is_authenticated:
        return redirect('customer_dashboard')

    verification = _get_active_verification(request)
    if verification is None or not verification.is_code_verified:
        messages.error(request, 'Verify your email code before setting a new password.')
        return redirect('password_reset_verify')

    form = PasswordResetPasswordForm(request.POST or None, user=verification.user)

    if request.method == 'POST' and form.is_valid():
        try:
            complete_password_reset(verification, form.cleaned_data['password1'])
        except PasswordResetError as error:
            messages.error(request, str(error))
            return render(
                request,
                'account/password_reset_wizard/password.html',
                _wizard_context(3, form=form),
                status=429 if error.retry_after else 400,
            )

        clear_password_reset_session(request)
        messages.success(request, 'Your password has been updated. You can sign in now.')
        return redirect('account_login')

    return render(
        request,
        'account/password_reset_wizard/password.html',
        _wizard_context(3, form=form),
    )


@require_http_methods(['POST'])
def password_reset_resend(request):
    verification = _get_active_verification(request)
    if verification is None:
        messages.info(
            request,
            'If an account exists for that email, we sent a 6-digit verification code.',
        )
        return redirect('password_reset_verify')

    try:
        resend_verification_code(request, verification)
    except PasswordResetError as error:
        messages.error(request, str(error))
        response = redirect('password_reset_verify')
        if error.retry_after:
            response['Retry-After'] = str(error.retry_after)
        return response

    messages.success(request, 'A new verification code has been sent.')
    return redirect('password_reset_verify')
