import csv
import io
import json
from datetime import datetime, timezone
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q, Sum
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render

from app.helpers import generate_unique_access_codes, get_system_economy
from app.models import AccessCode, SystemSetting, Task, TaskSubmission, Transaction, User, Withdrawal


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(request, *args, **kwargs):
        if not request.user.is_admin:
            messages.error(request, 'Admin privilege required to access this area.')
            return redirect('main:dashboard')
        return view(request, *args, **kwargs)
    return wrapped


def _json_request(request):
    return request.content_type == 'application/json'


def _json_body(request):
    try:
        return json.loads(request.body or b'{}')
    except (json.JSONDecodeError, UnicodeDecodeError):
        return {}


def _attachment(content, content_type, filename):
    response = HttpResponse(content, content_type=content_type)
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


@admin_required
def dashboard(request):
    economy = get_system_economy()
    x_price = economy['x_price']
    total_users = User.objects.filter(is_admin=False).count()
    total_codes_count = AccessCode.objects.count()
    used_codes_count = AccessCode.objects.filter(is_used=True).count()
    total_tier1_paid = Transaction.objects.filter(tx_type='tier1_referral').aggregate(total=Sum('amount'))['total'] or 0.0
    total_tier2_paid = Transaction.objects.filter(tx_type='tier2_referral').aggregate(total=Sum('amount'))['total'] or 0.0
    total_task_rewards_paid = Transaction.objects.filter(tx_type='task_reward').aggregate(total=Sum('amount'))['total'] or 0.0
    pending_withdrawals_amount = Withdrawal.objects.filter(status='pending').aggregate(total=Sum('amount'))['total'] or 0.0
    return render(request, 'admin/dashboard.html', {
        'total_users': total_users,
        'total_codes_count': total_codes_count,
        'used_codes_count': used_codes_count,
        'unused_codes_count': total_codes_count - used_codes_count,
        'gross_code_revenue': used_codes_count * x_price,
        'total_commissions_paid': total_tier1_paid + total_tier2_paid,
        'total_task_rewards_paid': total_task_rewards_paid,
        'total_withdrawn_paid': Withdrawal.objects.filter(status='paid').aggregate(total=Sum('amount'))['total'] or 0.0,
        'house_net_margin': used_codes_count * x_price - total_tier1_paid - total_tier2_paid - total_task_rewards_paid,
        'pending_submissions_count': TaskSubmission.objects.filter(status='pending').count(),
        'pending_withdrawals_count': Withdrawal.objects.filter(status='pending').count(),
        'pending_withdrawals_amount': pending_withdrawals_amount,
        'recent_pending_submissions': TaskSubmission.objects.filter(status='pending').order_by('created_at')[:5],
        'economy': economy,
    })


@admin_required
def codes(request):
    economy = get_system_economy()
    if request.method == 'POST' and request.POST.get('action') == 'generate':
        try:
            count = int(request.POST.get('count', 10))
            if not 1 <= count <= 1000:
                messages.error(request, 'Please generate between 1 and 1,000 codes per batch.')
                return redirect('admin:codes')
        except (ValueError, TypeError):
            count = 10
        prefix = request.POST.get('prefix', 'QP').strip().upper() or 'QP'
        batch_id = f"BATCH-{datetime.now(timezone.utc):%Y%m%d%H%M%S}"
        new_codes = generate_unique_access_codes(count, prefix, batch_id, request.user.pk)
        AccessCode.objects.bulk_create(new_codes)
        messages.success(request, f'Successfully generated {count} access codes (Batch ID: {batch_id})! You can download them below.')
        return redirect(f'/admin/codes?batch_id={batch_id}')

    filter_status = request.GET.get('status', 'all')
    batch_filter = request.GET.get('batch_id', '').strip()
    search = request.GET.get('q', '').strip()
    query = AccessCode.objects.all()
    if filter_status == 'unused':
        query = query.filter(is_used=False)
    elif filter_status == 'used':
        query = query.filter(is_used=True)
    if batch_filter:
        query = query.filter(batch_id=batch_filter)
    if search:
        query = query.filter(code__icontains=search)
    return render(request, 'admin/codes.html', {
        'codes': query.order_by('-created_at')[:200],
        'filter_status': filter_status,
        'batch_filter': batch_filter,
        'search': search,
        'batches': [batch for batch in AccessCode.objects.order_by('-batch_id').values_list('batch_id', flat=True).distinct() if batch],
        'economy': economy,
    })


@admin_required
def export_codes(request, format_type):
    filter_status = request.GET.get('status', 'unused')
    batch_filter = request.GET.get('batch_id', '').strip()
    query = AccessCode.objects.all()
    if filter_status == 'unused':
        query = query.filter(is_used=False)
    elif filter_status == 'used':
        query = query.filter(is_used=True)
    if batch_filter:
        query = query.filter(batch_id=batch_filter)
    codes = query.order_by('-created_at')
    timestamp = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')
    if format_type == 'txt':
        return _attachment('\n'.join(code.code for code in codes), 'text/plain', f'access_codes_{filter_status}_{timestamp}.txt')
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Access Code', 'Status', 'Batch ID', 'Created At', 'Used By', 'Used At'])
    for code in codes:
        writer.writerow([
            code.code, 'Used' if code.is_used else 'Available', code.batch_id or '',
            code.created_at.strftime('%Y-%m-%d %H:%M:%S') if code.created_at else '',
            code.used_by.username if code.used_by else '',
            code.used_at.strftime('%Y-%m-%d %H:%M:%S') if code.used_at else '',
        ])
    return _attachment(output.getvalue(), 'text/csv', f'access_codes_{filter_status}_{timestamp}.csv')


@admin_required
def reviews(request):
    economy = get_system_economy()
    filter_status = request.GET.get('status', 'pending')
    query = TaskSubmission.objects.select_related('task', 'user')
    if filter_status in ('pending', 'approved', 'rejected'):
        query = query.filter(status=filter_status)
    ordering = 'created_at' if filter_status == 'pending' else '-created_at'
    return render(request, 'admin/reviews.html', {
        'submissions': query.order_by(ordering),
        'filter_status': filter_status,
        'pending_count': TaskSubmission.objects.filter(status='pending').count(),
        'economy': economy,
    })


@admin_required
def approve_submission(request, submission_id):
    submission = get_object_or_404(TaskSubmission.objects.select_related('task', 'user'), pk=submission_id)
    if submission.status == 'approved':
        if _json_request(request):
            return JsonResponse({'success': False, 'message': 'Already approved'}, status=400)
        messages.info(request, 'This submission is already approved.')
        return redirect('admin:reviews')
    economy = get_system_economy()
    reward = submission.task.reward_amount if submission.task.reward_amount is not None else economy['task_reward']
    with transaction.atomic():
        user = User.objects.select_for_update().get(pk=submission.user_id)
        user.wallet_balance += reward
        user.total_earned += reward
        user.tasks_completed_count += 1
        user.save(update_fields=['wallet_balance', 'total_earned', 'tasks_completed_count'])
        submission.status = 'approved'
        submission.reward_paid = reward
        submission.reviewed_by = request.user
        submission.reviewed_at = datetime.now(timezone.utc)
        submission.rejection_reason = None
        submission.save(update_fields=['status', 'reward_paid', 'reviewed_by', 'reviewed_at', 'rejection_reason'])
        Transaction.objects.create(
            user=user, amount=reward, tx_type='task_reward',
            description=f'Reward for completing quest: "{submission.task.title}"',
            reference_id=str(submission.pk),
        )
    message = f"Approved! {economy['currency_symbol']}{reward:,.2f} credited to @{user.username}."
    if _json_request(request):
        return JsonResponse({'success': True, 'message': message, 'reward': reward, 'submission_id': submission.pk})
    messages.success(request, f'Submission #{submission.pk} approved! {economy["currency_symbol"]}{reward:,.2f} credited to @{user.username}.')
    return redirect('admin:reviews')


@admin_required
def reject_submission(request, submission_id):
    submission = get_object_or_404(TaskSubmission, pk=submission_id)
    reason = request.POST.get('reason') or (_json_body(request).get('reason') if _json_request(request) else None) or 'Task requirements not satisfied or invalid screenshot'
    submission.status = 'rejected'
    submission.rejection_reason = reason
    submission.reviewed_by = request.user
    submission.reviewed_at = datetime.now(timezone.utc)
    submission.save(update_fields=['status', 'rejection_reason', 'reviewed_by', 'reviewed_at'])
    if _json_request(request):
        return JsonResponse({'success': True, 'message': f'Submission #{submission.pk} rejected.', 'submission_id': submission.pk, 'reason': reason})
    messages.warning(request, f'Submission #{submission.pk} rejected with reason: "{reason}".')
    return redirect('admin:reviews')


@admin_required
def tasks(request):
    economy = get_system_economy()
    if request.method == 'POST' and request.POST.get('action') == 'create':
        title = request.POST.get('title', '').strip()
        category = request.POST.get('category', 'Social').strip()
        target_url = request.POST.get('url', '').strip()
        instructions = request.POST.get('instructions', '').strip()
        reward_str = request.POST.get('reward_amount', '').strip()
        if not title or not target_url or not instructions:
            messages.error(request, 'Title, target link URL, and instructions are required.')
        else:
            try:
                reward = float(reward_str) if reward_str else None
                Task.objects.create(title=title, category=category, url=target_url, instructions=instructions, reward_amount=reward, is_active=True)
                messages.success(request, f'Task "{title}" created successfully!')
            except ValueError:
                messages.error(request, 'Reward must be a valid number.')
        return redirect('admin:tasks')
    return render(request, 'admin/tasks.html', {'tasks': Task.objects.order_by('-created_at'), 'economy': economy})


@admin_required
def toggle_task(request, task_id):
    task = get_object_or_404(Task, pk=task_id)
    task.is_active = not task.is_active
    task.save(update_fields=['is_active'])
    messages.info(request, f'Task "{task.title}" has been {"activated" if task.is_active else "paused"}.')
    return redirect('admin:tasks')


@admin_required
def delete_task(request, task_id):
    task = get_object_or_404(Task, pk=task_id)
    title = task.title
    task.delete()
    messages.info(request, f'Task "{title}" deleted successfully.')
    return redirect('admin:tasks')


@admin_required
def withdrawals(request):
    economy = get_system_economy()
    filter_status = request.GET.get('status', 'pending')
    query = Withdrawal.objects.select_related('user')
    if filter_status in ('pending', 'paid', 'rejected'):
        query = query.filter(status=filter_status)
    ordering = 'created_at' if filter_status == 'pending' else '-created_at'
    return render(request, 'admin/withdrawals.html', {
        'withdrawals': query.order_by(ordering),
        'filter_status': filter_status,
        'pending_count': Withdrawal.objects.filter(status='pending').count(),
        'economy': economy,
    })


@admin_required
def pay_withdrawal(request, withdrawal_id):
    withdrawal = get_object_or_404(Withdrawal.objects.select_related('user'), pk=withdrawal_id)
    if withdrawal.status == 'paid':
        messages.info(request, 'Withdrawal is already marked as paid.')
        return redirect('admin:withdrawals')
    withdrawal.status = 'paid'
    withdrawal.admin_notes = request.POST.get('notes', '').strip()
    withdrawal.processed_at = datetime.now(timezone.utc)
    withdrawal.save(update_fields=['status', 'admin_notes', 'processed_at'])
    messages.success(request, f'Withdrawal #{withdrawal.pk} marked as PAID for @{withdrawal.user.username} ({withdrawal.bank_name} - {withdrawal.account_number}).')
    return redirect('admin:withdrawals')


@admin_required
def reject_withdrawal(request, withdrawal_id):
    with transaction.atomic():
        withdrawal = get_object_or_404(Withdrawal.objects.select_for_update().select_related('user'), pk=withdrawal_id)
        if withdrawal.status != 'pending':
            messages.warning(request, 'Only pending withdrawals can be rejected and refunded.')
            return redirect('admin:withdrawals')
        reason = request.POST.get('reason', 'Invalid bank details or fraud check').strip()
        user = User.objects.select_for_update().get(pk=withdrawal.user_id)
        user.wallet_balance += withdrawal.amount
        user.save(update_fields=['wallet_balance'])
        withdrawal.status = 'rejected'
        withdrawal.admin_notes = reason
        withdrawal.processed_at = datetime.now(timezone.utc)
        withdrawal.save(update_fields=['status', 'admin_notes', 'processed_at'])
        Transaction.objects.create(
            user=user, amount=withdrawal.amount, tx_type='refund',
            description=f'Refund for rejected withdrawal #{withdrawal.pk}: {reason}',
            reference_id=f'REFUND-{withdrawal.pk}',
        )
    symbol = SystemSetting.get('currency_symbol', '₦')
    messages.warning(request, f"Withdrawal #{withdrawal.pk} rejected and {symbol}{withdrawal.amount:,.2f} refunded back to @{user.username}'s wallet.")
    return redirect('admin:withdrawals')


@admin_required
def export_withdrawals_csv(request):
    pending_only = request.GET.get('pending_only', 'true') == 'true'
    query = Withdrawal.objects.select_related('user')
    if pending_only:
        query = query.filter(status='pending')
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['ID', 'Username', 'Amount', 'Bank Name', 'Account Number', 'Account Name', 'Status', 'Requested Date'])
    for item in query.order_by('created_at'):
        writer.writerow([item.pk, item.user.username, item.amount, item.bank_name, item.account_number, item.account_name, item.status, item.created_at.strftime('%Y-%m-%d %H:%M:%S')])
    timestamp = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')
    return _attachment(output.getvalue(), 'text/csv', f'friday_payouts_{timestamp}.csv')


@admin_required
def users(request):
    economy = get_system_economy()
    search = request.GET.get('q', '').strip()
    query = User.objects.all()
    if search:
        query = query.filter(Q(username__icontains=search) | Q(referral_code__icontains=search))
    return render(request, 'admin/users.html', {'users': query.order_by('-created_at')[:150], 'search': search, 'economy': economy})


@admin_required
def toggle_user_status(request, user_id):
    user = get_object_or_404(User, pk=user_id)
    if user.pk == request.user.pk:
        messages.error(request, 'You cannot deactivate your own admin account.')
        return redirect('admin:users')
    user.is_active = not user.is_active
    user.save(update_fields=['is_active'])
    messages.info(request, f'User @{user.username} has been {"activated" if user.is_active else "deactivated"}.')
    return redirect('admin:users')


@admin_required
def settings_view(request):
    if request.method == 'POST':
        x_price = request.POST.get('access_code_price', '5000').strip()
        currency_symbol = request.POST.get('currency_symbol', '₦').strip()
        site_name = request.POST.get('site_name', 'QuestPlatform').strip()
        allow_any_day = 'true' if request.POST.get('allow_any_day_withdrawals') else 'false'
        ads_enabled = 'true' if request.POST.get('google_ads_enabled') else 'false'
        ads_client_id = request.POST.get('google_ads_client_id', '').strip()
        try:
            float(x_price)
        except ValueError:
            messages.error(request, 'Access Code Price ($X) must be a valid number.')
            return redirect('admin:settings')
        SystemSetting.set('access_code_price', x_price, 'Base access code price X')
        SystemSetting.set('currency_symbol', currency_symbol, 'Platform currency symbol')
        SystemSetting.set('site_name', site_name, 'Platform name')
        SystemSetting.set('allow_any_day_withdrawals', allow_any_day, 'Unlock withdrawals on any day')
        SystemSetting.set('google_ads_enabled', ads_enabled, 'Toggle Google Ads')
        SystemSetting.set('google_ads_client_id', ads_client_id, 'Google AdSense Publisher ID')
        messages.success(request, 'Platform economy and settings updated successfully!')
        return redirect('admin:settings')
    return render(request, 'admin/settings.html', {'economy': get_system_economy()})
