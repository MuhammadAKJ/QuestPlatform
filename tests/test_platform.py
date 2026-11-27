from django.contrib.auth import authenticate
from django.test import TestCase

from app.models import AccessCode, SystemSetting, Task, TaskSubmission, Transaction, User, Withdrawal


class QuestPlatformTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username='admin', password='admin1234', is_admin=True,
            referral_code='ADMIN-TEST', bank_name='Test Bank',
            account_number='1234567890', account_name='Admin Payout',
        )
        AccessCode.objects.bulk_create([
            AccessCode(code=f'QP-TEST-000{i}', created_by=cls.admin)
            for i in range(1, 4)
        ])
        SystemSetting.objects.bulk_create([
            SystemSetting(key='access_code_price', value='5000'),
            SystemSetting(key='currency_symbol', value='₦'),
            SystemSetting(key='allow_any_day_withdrawals', value='false'),
        ])

    def test_django_superuser_and_model_backend(self):
        superuser = User.objects.create_superuser(username='rootuser', password='password123')

        self.assertTrue(superuser.is_staff)
        self.assertTrue(superuser.is_superuser)
        self.assertTrue(superuser.is_admin)
        self.assertTrue(superuser.referral_code)
        self.assertEqual(authenticate(username='rootuser', password='password123'), superuser)

    def test_two_tier_referral_economics(self):
        self.client.post('/register', data={
            'username': 'usera', 'password': 'password123',
            'confirm_password': 'password123', 'access_code': 'QP-TEST-0001',
        })
        user_a = User.objects.get(username='usera')
        self.assertEqual(user_a.wallet_balance, 0.0)
        self.client.get('/logout')

        self.client.post('/register', data={
            'username': 'userb', 'password': 'password123',
            'confirm_password': 'password123', 'access_code': 'QP-TEST-0002',
            'referral_code': user_a.referral_code,
        })
        user_b = User.objects.get(username='userb')
        user_a.refresh_from_db()
        self.assertEqual(user_a.wallet_balance, 1000.0)
        self.assertEqual(user_a.referral_earnings, 1000.0)
        self.assertEqual(user_a.tier1_count, 1)
        self.client.get('/logout')

        self.client.post('/register', data={
            'username': 'userc', 'password': 'password123',
            'confirm_password': 'password123', 'access_code': 'QP-TEST-0003',
            'referral_code': user_b.referral_code,
        })
        user_a.refresh_from_db()
        user_b.refresh_from_db()
        self.assertEqual(user_b.wallet_balance, 1000.0)
        self.assertEqual(user_a.wallet_balance, 1250.0)
        self.assertEqual(user_a.tier2_count, 1)
        self.assertEqual(Transaction.objects.count(), 3)

    def test_registration_and_login_pages_render(self):
        self.assertEqual(self.client.get('/').status_code, 200)
        register_response = self.client.get('/register')
        self.assertEqual(register_response.status_code, 200)
        self.assertContains(register_response, 'https://wa.me/?text=')
        self.assertContains(register_response, 'Request an access code on WhatsApp')
        self.assertEqual(self.client.get('/login').status_code, 200)

    def test_user_and_admin_pages_render(self):
        user = User.objects.create_user(username='viewer', password='password123', referral_code='VIEW-1234')
        self.client.force_login(user)
        task = Task.objects.create(title='Visible quest', url='https://example.com', instructions='Complete this.')
        for path in ('/dashboard', '/quests', f'/quests/{task.pk}', '/referrals', '/leaderboard', '/wallet', '/profile', '/rules'):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)

        self.client.force_login(self.admin)
        for path in ('/admin/', '/admin/codes', '/admin/reviews', '/admin/tasks', '/admin/withdrawals', '/admin/users', '/admin/settings'):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                if path == '/admin/codes':
                    self.assertIn(b'/admin/codes/export/csv?status=all', response.content)

    def test_admin_approval_credits_task_reward(self):
        user = User.objects.create_user(username='quester', password='password123', referral_code='QUEST-123')
        task = Task.objects.create(title='Test quest', url='https://example.com', instructions='Complete it.')
        submission = TaskSubmission.objects.create(task=task, user=user, screenshot_path='proof.png')
        self.client.force_login(self.admin)

        response = self.client.post(
            f'/admin/reviews/{submission.pk}/approve',
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)
        submission.refresh_from_db()
        user.refresh_from_db()
        self.assertEqual(submission.status, 'approved')
        self.assertEqual(submission.reward_paid, 125.0)
        self.assertEqual(user.wallet_balance, 125.0)
        self.assertEqual(user.total_earned, 125.0)
        self.assertEqual(user.tasks_completed_count, 1)

    def test_admin_access_code_generation_and_exports(self):
        self.client.force_login(self.admin)
        response = self.client.post('/admin/codes', {'action': 'generate', 'count': '25', 'prefix': 'VIP'})
        self.assertEqual(response.status_code, 302)
        csv_response = self.client.get('/admin/codes/export/csv?status=unused')
        txt_response = self.client.get('/admin/codes/export/txt?status=unused')
        self.assertEqual(csv_response.status_code, 200)
        self.assertIn('Access Code,Status,Batch ID', csv_response.content.decode())
        self.assertEqual(txt_response.status_code, 200)
        self.assertIn('VIP-', txt_response.content.decode())

    def test_profile_withdrawal_and_rejection_refund(self):
        user = User.objects.create_user(
            username='payout_user', password='password123', referral_code='PAY-99',
            wallet_balance=20000.0, referral_earnings=10000.0,
        )
        self.client.force_login(user)
        response = self.client.post('/profile', {
            'action': 'update_bank', 'bank_name': 'Access Bank',
            'account_number': '0123456789', 'account_name': 'Payout User',
        })
        self.assertEqual(response.status_code, 302)
        user.refresh_from_db()
        self.assertEqual(user.bank_name, 'Access Bank')

        SystemSetting.objects.update_or_create(key='allow_any_day_withdrawals', defaults={'value': 'true'})
        response = self.client.post('/wallet', {'amount': '5000'})
        self.assertEqual(response.status_code, 302)
        user.refresh_from_db()
        self.assertEqual(user.wallet_balance, 15000.0)
        withdrawal = Withdrawal.objects.get(user=user)

        self.client.force_login(self.admin)
        response = self.client.post(f'/admin/withdrawals/{withdrawal.pk}/reject', {'reason': 'Bank network timeout'})
        self.assertEqual(response.status_code, 302)
        withdrawal.refresh_from_db()
        user.refresh_from_db()
        self.assertEqual(withdrawal.status, 'rejected')
        self.assertEqual(user.wallet_balance, 20000.0)

    def test_post_forms_include_csrf_and_csrf_middleware_enforces_token(self):
        from django.test import Client

        client = Client(enforce_csrf_checks=True)
        login_page = client.get('/login')
        self.assertEqual(login_page.status_code, 200)
        self.assertIn(b'name="csrfmiddlewaretoken"', login_page.content)
        self.assertEqual(client.post('/login', {'username': 'nobody', 'password': 'bad'}).status_code, 403)
