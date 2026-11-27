from datetime import datetime, timezone

from django.contrib.auth import authenticate, login, logout
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme

from app.helpers import flash, generate_referral_code, get_system_economy
from app.models import AccessCode, Transaction, User


def register(request):
    if request.user.is_authenticated:
        return redirect('main:dashboard')
    ref_param = request.GET.get('ref', '').strip()

    if request.method == 'POST':
        username = request.POST.get('username', '').strip().lower()
        password = request.POST.get('password', '').strip()
        confirm_password = request.POST.get('confirm_password', '').strip()
        access_code_str = request.POST.get('access_code', '').strip().upper()
        referral_code_str = request.POST.get('referral_code', '').strip().upper()
        ref_code = referral_code_str or ref_param

        def invalid(message, category='danger'):
            flash(request, message, category)
            return render(request, 'auth/register.html', {'ref_code': ref_code})

        if not username or not password or not access_code_str:
            return invalid('Username, password, and an access code are required.')
        if len(username) < 3 or len(username) > 30 or not username.isalnum():
            return invalid('Username must be 3-30 alphanumeric characters (letters and numbers only).')
        if len(password) < 6:
            return invalid('Password must be at least 6 characters long.')
        if password != confirm_password:
            return invalid('Passwords do not match.')
        if User.objects.filter(username=username).exists():
            return invalid('Username is already taken. Please choose another.')

        with transaction.atomic():
            access_code = AccessCode.objects.select_for_update().filter(code=access_code_str).first()
            if not access_code:
                return invalid('Invalid Access Code. Please check and try again.')
            if access_code.is_used:
                return invalid('This Access Code has already been activated.')

            sponsor = User.objects.filter(referral_code=referral_code_str).first() if referral_code_str else None
            if referral_code_str and not sponsor:
                flash(request, f'Referral code "{referral_code_str}" was not found. Proceeding without a referrer.', 'warning')

            user = User(username=username, referral_code=generate_referral_code(username), referred_by=sponsor)
            user.set_password(password)
            user.save()
            access_code.is_used = True
            access_code.used_by = user
            access_code.used_at = datetime.now(timezone.utc)
            access_code.save(update_fields=['is_used', 'used_by', 'used_at'])

            economy = get_system_economy()
            if sponsor:
                tier1_amount = economy['tier1_reward']
                sponsor.wallet_balance += tier1_amount
                sponsor.referral_earnings += tier1_amount
                sponsor.total_earned += tier1_amount
                sponsor.save(update_fields=['wallet_balance', 'referral_earnings', 'total_earned'])
                Transaction.objects.create(
                    user=sponsor,
                    amount=tier1_amount,
                    tx_type='tier1_referral',
                    description=f'Direct Referral Commission from @{user.username}',
                    reference_id=str(user.pk),
                )
                tier2_sponsor = sponsor.referred_by
                if tier2_sponsor:
                    tier2_amount = economy['tier2_reward']
                    tier2_sponsor.wallet_balance += tier2_amount
                    tier2_sponsor.referral_earnings += tier2_amount
                    tier2_sponsor.total_earned += tier2_amount
                    tier2_sponsor.save(update_fields=['wallet_balance', 'referral_earnings', 'total_earned'])
                    Transaction.objects.create(
                        user=tier2_sponsor,
                        amount=tier2_amount,
                        tx_type='tier2_referral',
                        description=f'Tier-2 Referral Commission from @{user.username} (via @{sponsor.username})',
                        reference_id=str(user.pk),
                    )

        login(request, user, backend='app.auth_backend.UserBackend')
        flash(request, f'Welcome aboard, @{user.username}! Your account has been activated.', 'success')
        return redirect('main:dashboard')

    return render(request, 'auth/register.html', {'ref_code': ref_param})


def login_view(request):
    if request.user.is_authenticated:
        return redirect('main:dashboard')
    if request.method == 'POST':
        username = request.POST.get('username', '').strip().lower()
        password = request.POST.get('password', '').strip()
        user = authenticate(request, username=username, password=password)
        if user:
            login(request, user)
            flash(request, f'Welcome back, @{user.username}!', 'success')
            next_page = request.GET.get('next')
            if next_page and url_has_allowed_host_and_scheme(next_page, {request.get_host()}):
                return redirect(next_page)
            return redirect('admin:dashboard' if user.is_admin else 'main:dashboard')
        flash(request, 'Invalid username or password. Please try again.', 'danger')
    return render(request, 'auth/login.html')


def logout_view(request):
    if request.user.is_authenticated:
        logout(request)
        flash(request, 'You have been logged out securely.', 'info')
    return redirect('auth:login')
