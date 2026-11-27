import secrets
import string
from datetime import datetime, timedelta, timezone
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from PIL import Image

from app.models import AccessCode, SystemSetting, User


def flash(request, message, category='info'):
    """Add a Django message, mapping Flask-style category names."""
    levels = {
        'success': messages.SUCCESS,
        'warning': messages.WARNING,
        'danger': messages.ERROR,
        'error': messages.ERROR,
        'info': messages.INFO,
    }
    messages.add_message(request, levels.get(category, messages.INFO), message, extra_tags=category)


def get_system_economy():
    """Return a dict of platform-wide economy settings."""
    try:
        x_price = float(SystemSetting.get('access_code_price', str(settings.DEFAULT_ACCESS_CODE_PRICE)))
    except (ValueError, TypeError):
        x_price = settings.DEFAULT_ACCESS_CODE_PRICE

    currency_symbol = SystemSetting.get('currency_symbol', settings.DEFAULT_CURRENCY_SYMBOL)
    site_name = SystemSetting.get('site_name', settings.DEFAULT_SITE_NAME)
    allow_any_day = SystemSetting.get('allow_any_day_withdrawals', 'false').lower() == 'true'
    now_utc = datetime.now(timezone.utc)
    is_friday = now_utc.weekday() == 4
    days_until_friday = (4 - now_utc.weekday()) % 7
    if days_until_friday == 0 and not is_friday:
        days_until_friday = 7

    return {
        'x_price': x_price,
        'currency_symbol': currency_symbol,
        'site_name': site_name,
        'tier1_reward': x_price / 5.0,
        'tier2_reward': x_price / 20.0,
        'task_reward': x_price / 40.0,
        'min_withdrawal': x_price * 2.0,
        'allow_any_day_withdrawals': allow_any_day,
        'is_friday': is_friday,
        'can_withdraw_today': allow_any_day or is_friday,
        'next_friday_date': (now_utc + timedelta(days=days_until_friday)).strftime('%A, %b %d, %Y'),
        'google_ads_enabled': SystemSetting.get('google_ads_enabled', 'false').lower() == 'true',
        'google_ads_client_id': SystemSetting.get('google_ads_client_id', ''),
    }


def format_currency(amount, symbol=None):
    amount = amount or 0.0
    symbol = symbol or SystemSetting.get('currency_symbol', settings.DEFAULT_CURRENCY_SYMBOL)
    return f'{symbol}{amount:,.2f}'


def generate_random_code_segment(length=4):
    chars = string.ascii_uppercase + string.digits
    chars = chars.translate(str.maketrans('', '', '0O1I'))
    return ''.join(secrets.choice(chars) for _ in range(length))


def generate_access_code(prefix='QP'):
    return f'{prefix}-{generate_random_code_segment()}-{generate_random_code_segment()}'


def generate_unique_access_codes(count=1, prefix='QP', batch_id=None, admin_id=None):
    existing_codes = set(AccessCode.objects.values_list('code', flat=True))
    generated = set()
    codes = []
    while len(codes) < count:
        code = generate_access_code(prefix)
        if code not in existing_codes and code not in generated:
            generated.add(code)
            codes.append(AccessCode(code=code, batch_id=batch_id, created_by_id=admin_id))
    return codes


def generate_referral_code(username):
    clean_user = ''.join(char for char in username if char.isalnum()).upper()[:6] or 'QUEST'
    for _ in range(20):
        candidate = f'{clean_user}-{generate_random_code_segment()}'
        if not User.objects.filter(referral_code=candidate).exists():
            return candidate
    return f'REF-{secrets.token_hex(4).upper()}'


def save_proof_screenshot(upload):
    filename = getattr(upload, 'name', '')
    extension = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
    if extension not in settings.ALLOWED_UPLOAD_EXTENSIONS:
        raise ValueError('Invalid file format. Please upload a PNG, JPG, or WEBP image.')
    if upload.size > settings.MAX_UPLOAD_SIZE:
        raise ValueError('The screenshot must be 10 MB or smaller.')

    upload_dir = Path(settings.MEDIA_ROOT) / 'proofs'
    upload_dir.mkdir(parents=True, exist_ok=True)
    safe_extension = 'jpg' if extension == 'jpeg' else extension
    created_name = f'proof_{datetime.now(timezone.utc):%Y%m%d_%H%M%S}_{secrets.token_hex(6)}.{safe_extension}'
    target_path = upload_dir / created_name

    try:
        image = Image.open(upload)
        image.thumbnail((1920, 1920), Image.Resampling.LANCZOS)
        if safe_extension in ('jpg', 'jpeg') and image.mode in ('RGBA', 'P'):
            image = image.convert('RGB')
        image.save(target_path, optimize=True, quality=85)
    except Exception as error:
        target_path.unlink(missing_ok=True)
        raise ValueError('The uploaded file is not a valid image.') from error
    return created_name
