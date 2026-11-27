import os

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'questplatform.settings')

import django

django.setup()

from django.core.management import call_command

from app.helpers import generate_unique_access_codes
from app.models import AccessCode, SystemSetting, Task, User


def seed_database():
    call_command('migrate', interactive=False, fake_initial=True)
    defaults = [
        ('access_code_price', '5000', 'Base access code price X'),
        ('currency_symbol', '₦', 'Platform currency symbol'),
        ('site_name', 'QuestPlatform', 'Brand name'),
        ('allow_any_day_withdrawals', 'false', 'Unlock withdrawals on any day'),
        ('google_ads_enabled', 'false', 'Toggle Google Ads'),
        ('google_ads_client_id', '', 'Google AdSense Publisher ID'),
    ]
    for key, value, description in defaults:
        SystemSetting.objects.get_or_create(key=key, defaults={'value': value, 'description': description})

    admin = User.objects.filter(username='admin').first()
    if not admin:
        admin_password = os.environ.get('INITIAL_ADMIN_PASSWORD')
        if not admin_password:
            raise RuntimeError('Set INITIAL_ADMIN_PASSWORD before seeding the initial admin account.')
        admin = User.objects.create_user(
            username='admin', password=admin_password, is_admin=True,
            referral_code='ADMIN-MASTER', bank_name='Standard Bank',
            account_number='0011223344', account_name='Platform Admin',
        )
        print('Created initial admin account.')

    if not Task.objects.exists():
        Task.objects.bulk_create([
            Task(title='Subscribe to Official YouTube Channel', category='Social Media', url='https://youtube.com', instructions='1. Open our YouTube channel.\n2. Subscribe and turn on notifications.\n3. Upload a screenshot showing the subscription.'),
            Task(title='Join Official Telegram Community', category='Telegram/Discord', url='https://t.me', instructions='1. Open the Telegram link and join the channel.\n2. Upload a clear screenshot showing you joined.'),
            Task(title='Follow & Retweet on X (Twitter)', category='Social Media', url='https://x.com', instructions='1. Follow the official profile on X.\n2. Like and repost the quest announcement.\n3. Upload a screenshot as proof.'),
            Task(title='5-Star Rating & Review on App Store', category='Review & Rating', url='https://play.google.com', instructions='1. Visit the app store page.\n2. Leave an honest review.\n3. Upload a screenshot of the published review.', reward_amount=250.0),
        ])

    if not AccessCode.objects.exists():
        AccessCode.objects.bulk_create(generate_unique_access_codes(15, 'QP', 'DEMO-LAUNCH', admin.pk))

    if not User.objects.filter(username='victor_quest').exists():
        victor = User.objects.create_user(
            username='victor_quest', password='password123', referral_code='VICTOR-7890',
            referred_by=admin, wallet_balance=15000.0, referral_earnings=12000.0,
            total_earned=15000.0, tasks_completed_count=12, bank_name='Access Bank',
            account_number='0123456789', account_name='Victor Quest',
        )
        sarah = User.objects.create_user(
            username='sarah_pro', password='password123', referral_code='SARAH-4321',
            referred_by=victor, wallet_balance=8500.0, referral_earnings=7000.0,
            total_earned=8500.0, tasks_completed_count=8, bank_name='GTBank',
            account_number='9876543210', account_name='Sarah Johnson',
        )
        User.objects.create_user(
            username='emmanuel_k', password='password123', referral_code='EMMA-9988',
            referred_by=sarah, wallet_balance=4000.0, referral_earnings=3000.0,
            total_earned=4000.0, tasks_completed_count=5, bank_name='Zenith Bank',
            account_number='2233445566', account_name='Emmanuel K',
        )
    print('Seed complete.')


if __name__ == '__main__':
    seed_database()
