from datetime import datetime, timezone

from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from app.helpers import flash, get_system_economy, save_proof_screenshot
from app.models import Task, TaskSubmission, Transaction, User, Withdrawal


def index(request):
    if request.user.is_authenticated:
        return redirect('main:dashboard')
    economy = get_system_economy()
    return render(request, 'user/landing.html', {
        'top_referrers': User.objects.filter(is_admin=False).order_by('-referral_earnings')[:5],
        'recent_tasks_count': Task.objects.filter(is_active=True).count(),
        'total_users_count': User.objects.filter(is_admin=False).count(),
        'economy': economy,
    })


@login_required
def dashboard(request):
    economy = get_system_economy()
    user = request.user
    submitted_ids = TaskSubmission.objects.filter(
        user=user, status__in=('pending', 'approved')
    ).values_list('task_id', flat=True)
    available_tasks = Task.objects.filter(is_active=True).exclude(pk__in=submitted_ids).order_by('-created_at')[:6]
    return render(request, 'user/dashboard.html', {
        'tier1_count': user.tier1_count,
        'tier2_count': user.tier2_count,
        'withdrawal_qualified': user.is_withdrawal_qualified(economy['x_price']),
        'progress_pct': user.withdrawal_progress_percentage(economy['x_price']),
        'available_tasks': available_tasks,
        'recent_txs': user.transactions.all()[:5],
        'recent_submissions': user.submissions.order_by('-created_at')[:5],
        'economy': economy,
    })


@login_required
def quests(request):
    economy = get_system_economy()
    category = request.GET.get('category', '').strip()
    task_query = Task.objects.filter(is_active=True)
    if category:
        task_query = task_query.filter(category=category)
    user_submissions = {
        submission.task_id: submission
        for submission in TaskSubmission.objects.filter(user=request.user)
    }
    categories = list(Task.objects.order_by().values_list('category', flat=True).distinct())
    return render(request, 'user/quests.html', {
        'tasks': task_query.order_by('-created_at'),
        'user_submissions': user_submissions,
        'selected_category': category,
        'categories': [category for category in categories if category],
        'economy': economy,
    })


@login_required
def quest_detail(request, task_id):
    task = get_object_or_404(Task, pk=task_id)
    if not task.is_active:
        flash(request, 'This task is currently inactive.', 'warning')
        return redirect('main:quests')
    economy = get_system_economy()
    task_reward = task.reward_amount if task.reward_amount is not None else economy['task_reward']
    existing_sub = TaskSubmission.objects.filter(task=task, user=request.user).order_by('-created_at').first()

    def render_detail():
        return render(request, 'user/quest_detail.html', {
            'task': task, 'task_reward': task_reward, 'existing_sub': existing_sub,
        })

    if request.method == 'POST':
        if existing_sub and existing_sub.status in ('pending', 'approved'):
            flash(request, 'You have already submitted proof for this task.', 'warning')
            return redirect('main:quest_detail', task_id=task.pk)
        upload = request.FILES.get('screenshot')
        if not upload or not upload.name:
            flash(request, 'Please select a screenshot proof image to upload.', 'danger')
            return render_detail()
        try:
            filename = save_proof_screenshot(upload)
        except ValueError as error:
            flash(request, str(error), 'danger')
            return render_detail()
        TaskSubmission.objects.create(
            task=task,
            user=request.user,
            screenshot_path=filename,
            notes=request.POST.get('notes', '').strip(),
            status='pending',
        )
        flash(request, 'Screenshot proof submitted successfully! Admin will review and credit your wallet.', 'success')
        return redirect('main:quests')
    return render_detail()


@login_required
def referrals(request):
    economy = get_system_economy()
    user = request.user
    share_url = f"{request.build_absolute_uri('/').rstrip('/')}/register?ref={user.referral_code}"
    return render(request, 'user/referrals.html', {
        'tier1_count': user.tier1_count,
        'tier2_count': user.tier2_count,
        'ref_transactions': Transaction.objects.filter(
            user=user, tx_type__in=('tier1_referral', 'tier2_referral')
        ).order_by('-created_at'),
        'share_url': share_url,
        'share_text': f'Join QuestPlatform, complete easy tasks, and earn cash with me! Sign up using my link: {share_url}',
        'economy': economy,
    })


def leaderboard(request):
    economy = get_system_economy()
    return render(request, 'user/leaderboard.html', {
        'top_referrers': User.objects.filter(is_admin=False).order_by('-referral_earnings')[:20],
        'top_questers': User.objects.filter(is_admin=False).order_by('-tasks_completed_count')[:20],
        'economy': economy,
    })


@login_required
def wallet(request):
    economy = get_system_economy()
    user = request.user
    withdrawal_qualified = user.is_withdrawal_qualified(economy['x_price'])
    if request.method == 'POST':
        if not user.has_payout_details:
            flash(request, 'Please update your bank payout details in your Profile before requesting a withdrawal.', 'danger')
            return redirect('main:profile')
        if not withdrawal_qualified:
            needed = 2.0 * economy['x_price'] - user.referral_earnings
            flash(request, f"You must accumulate at least {economy['currency_symbol']}{2.0 * economy['x_price']:,.2f} in referral earnings to qualify. You need {economy['currency_symbol']}{needed:,.2f} more.", 'danger')
            return redirect('main:wallet')
        if not economy['can_withdraw_today']:
            flash(request, f"Withdrawals can only be requested on Fridays! Next payout window is {economy['next_friday_date']}.", 'warning')
            return redirect('main:wallet')
        try:
            amount = float(request.POST.get('amount', 0))
        except (ValueError, TypeError):
            flash(request, 'Please enter a valid withdrawal amount.', 'danger')
            return redirect('main:wallet')
        if amount <= 0:
            flash(request, 'Withdrawal amount must be greater than zero.', 'danger')
            return redirect('main:wallet')

        with transaction.atomic():
            locked_user = User.objects.select_for_update().get(pk=user.pk)
            if amount > locked_user.wallet_balance:
                flash(request, 'Requested amount exceeds your available wallet balance.', 'danger')
                return redirect('main:wallet')
            locked_user.wallet_balance -= amount
            locked_user.save(update_fields=['wallet_balance'])
            withdrawal = Withdrawal.objects.create(
                user=locked_user, amount=amount, bank_name=locked_user.bank_name,
                account_number=locked_user.account_number, account_name=locked_user.account_name,
                status='pending',
            )
            Transaction.objects.create(
                user=locked_user, amount=-amount, tx_type='withdrawal',
                description=f'Withdrawal request to {locked_user.bank_name} ({locked_user.account_number})',
                reference_id=f'W-{withdrawal.pk}',
            )
        flash(request, f"Withdrawal request for {economy['currency_symbol']}{amount:,.2f} submitted! It will be processed during the Friday payout cycle.", 'success')
        return redirect('main:wallet')

    return render(request, 'user/wallet.html', {
        'transactions': user.transactions.all(),
        'withdrawals': user.withdrawals.order_by('-created_at'),
        'withdrawal_qualified': withdrawal_qualified,
        'can_withdraw_today': economy['can_withdraw_today'],
        'economy': economy,
    })


@login_required
def profile(request):
    economy = get_system_economy()
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'update_bank':
            bank_name = request.POST.get('bank_name', '').strip()
            account_number = request.POST.get('account_number', '').strip()
            account_name = request.POST.get('account_name', '').strip()
            if not bank_name or not account_number or not account_name:
                flash(request, 'Please provide Bank Name, Account Number, and Account Name.', 'danger')
            else:
                request.user.bank_name = bank_name
                request.user.account_number = account_number
                request.user.account_name = account_name
                request.user.save(update_fields=['bank_name', 'account_number', 'account_name'])
                flash(request, 'Payout bank details updated successfully!', 'success')
            return redirect('main:profile')
        if action == 'change_password':
            current_pw = request.POST.get('current_password', '').strip()
            new_pw = request.POST.get('new_password', '').strip()
            confirm_pw = request.POST.get('confirm_password', '').strip()
            if not request.user.check_password(current_pw):
                flash(request, 'Current password is incorrect.', 'danger')
            elif len(new_pw) < 6:
                flash(request, 'New password must be at least 6 characters long.', 'danger')
            elif new_pw != confirm_pw:
                flash(request, 'New passwords do not match.', 'danger')
            else:
                request.user.set_password(new_pw)
                request.user.save(update_fields=['password_hash'])
                flash(request, 'Your password has been changed successfully.', 'success')
            return redirect('main:profile')
    return render(request, 'user/profile.html', {'economy': economy})


def rules(request):
    return render(request, 'user/rules.html', {'economy': get_system_economy()})
