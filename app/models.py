from django.conf import settings
from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.db import models
from django.utils import timezone


class UserManager(BaseUserManager):
    def create_user(self, username, password=None, **extra_fields):
        if not username:
            raise ValueError('A username is required.')
        username = self.model.normalize_username(username.strip()).lower()
        user = self.model(username=username, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, username, password=None, **extra_fields):
        if not extra_fields.get('referral_code'):
            from app.helpers import generate_referral_code

            extra_fields['referral_code'] = generate_referral_code(username)
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_admin', True)
        extra_fields.setdefault('is_active', True)
        if extra_fields['is_staff'] is not True:
            raise ValueError('Superusers must have is_staff=True.')
        if extra_fields['is_superuser'] is not True:
            raise ValueError('Superusers must have is_superuser=True.')
        return self.create_user(username, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    USERNAME_FIELD = 'username'
    REQUIRED_FIELDS = []
    objects = UserManager()

    username = models.CharField(max_length=64, unique=True, db_index=True)
    is_admin = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    referral_code = models.CharField(max_length=24, unique=True, db_index=True)
    referred_by = models.ForeignKey(
        'self', null=True, blank=True, on_delete=models.SET_NULL, related_name='direct_referrals',
    )
    wallet_balance = models.FloatField(default=0.0)
    referral_earnings = models.FloatField(default=0.0)
    total_earned = models.FloatField(default=0.0)
    tasks_completed_count = models.IntegerField(default=0)
    bank_name = models.CharField(max_length=128, null=True, blank=True)
    account_number = models.CharField(max_length=64, null=True, blank=True)
    account_name = models.CharField(max_length=128, null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = 'users'

    def get_username(self):
        return self.username

    @property
    def tier1_count(self):
        return self.direct_referrals.count()

    @property
    def tier2_count(self):
        return User.objects.filter(referred_by__in=self.direct_referrals.values('pk')).count()

    @property
    def has_payout_details(self):
        return bool(self.bank_name and self.account_number and self.account_name)

    def is_withdrawal_qualified(self, base_x_price):
        return self.referral_earnings >= 2.0 * base_x_price

    def withdrawal_progress_percentage(self, base_x_price):
        threshold = 2.0 * base_x_price
        if threshold <= 0:
            return 100.0
        return min(100.0, max(0.0, round(self.referral_earnings / threshold * 100.0, 1)))

    def __str__(self):
        return f'@{self.username}'


class AccessCode(models.Model):
    code = models.CharField(max_length=32, unique=True, db_index=True)
    is_used = models.BooleanField(default=False, db_index=True)
    batch_id = models.CharField(max_length=32, null=True, blank=True, db_index=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name='created_access_codes',
    )
    used_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name='used_access_codes',
    )
    created_at = models.DateTimeField(default=timezone.now)
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'access_codes'

    def __str__(self):
        return f'{self.code} (used={self.is_used})'


class Task(models.Model):
    title = models.CharField(max_length=255)
    category = models.CharField(max_length=64, default='Social')
    url = models.CharField(max_length=512)
    instructions = models.TextField()
    reward_amount = models.FloatField(null=True, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = 'tasks'

    def __str__(self):
        return self.title


class TaskSubmission(models.Model):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name='submissions')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='submissions')
    screenshot_path = models.CharField(max_length=255)
    notes = models.TextField(null=True, blank=True)
    status = models.CharField(max_length=32, default='pending', db_index=True)
    rejection_reason = models.CharField(max_length=255, null=True, blank=True)
    reward_paid = models.FloatField(default=0.0)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name='reviewed_submissions',
    )
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'task_submissions'

    def __str__(self):
        return f'Submission #{self.pk} task={self.task_id} user={self.user_id} status={self.status}'


class Withdrawal(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='withdrawals')
    amount = models.FloatField()
    bank_name = models.CharField(max_length=128)
    account_number = models.CharField(max_length=64)
    account_name = models.CharField(max_length=128)
    status = models.CharField(max_length=32, default='pending', db_index=True)
    admin_notes = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'withdrawals'

    def __str__(self):
        return f'Withdrawal #{self.pk} user={self.user_id} amount={self.amount} status={self.status}'


class Transaction(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='transactions')
    amount = models.FloatField()
    tx_type = models.CharField(max_length=32, db_index=True)
    description = models.CharField(max_length=255)
    reference_id = models.CharField(max_length=64, null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        db_table = 'transactions'
        ordering = ['-created_at']

    def __str__(self):
        return f'Transaction #{self.pk} user={self.user_id} amount={self.amount} type={self.tx_type}'


class SystemSetting(models.Model):
    key = models.CharField(max_length=64, primary_key=True)
    value = models.TextField()
    description = models.CharField(max_length=255, null=True, blank=True)

    class Meta:
        db_table = 'system_settings'

    @classmethod
    def get(cls, key, default=''):
        setting = cls.objects.filter(pk=key).first()
        return setting.value if setting else default

    @classmethod
    def set(cls, key, value, description=None):
        setting, created = cls.objects.get_or_create(
            key=key,
            defaults={'value': str(value), 'description': description},
        )
        if not created:
            setting.value = str(value)
            if description:
                setting.description = description
            setting.save(update_fields=['value', 'description'])

    def __str__(self):
        return f'{self.key}={self.value}'
