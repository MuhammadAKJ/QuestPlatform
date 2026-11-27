from datetime import datetime, timezone

from app.helpers import format_currency, get_system_economy


def platform_context(request):
    """Inject platform-wide economy data and helpers into every template."""
    try:
        economy = get_system_economy()
    except Exception:
        economy = {
            'x_price': 5000.0,
            'currency_symbol': '₦',
            'site_name': 'QuestPlatform',
            'tier1_reward': 1000.0,
            'tier2_reward': 250.0,
            'task_reward': 125.0,
            'min_withdrawal': 10000.0,
            'allow_any_day_withdrawals': False,
            'is_friday': False,
            'can_withdraw_today': False,
            'next_friday_date': 'Friday',
            'google_ads_enabled': False,
            'google_ads_client_id': '',
        }
    return {
        'economy': economy,
        'now_year': datetime.now(timezone.utc).year,
    }
