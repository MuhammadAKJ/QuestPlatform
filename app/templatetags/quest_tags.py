"""Custom template filters and tags for QuestPlatform."""
from django import template
from django.conf import settings

from app.models import SystemSetting

register = template.Library()


@register.filter(name='currency')
def currency_filter(amount, symbol=None):
    """Format a numeric amount as a currency string.

    Usage in templates:  {{ value|currency }}  or  {{ value|currency:"$" }}
    """
    try:
        amount = float(amount or 0)
    except (TypeError, ValueError):
        amount = 0.0
    if symbol is None:
        try:
            symbol = SystemSetting.get('currency_symbol', settings.DEFAULT_CURRENCY_SYMBOL)
        except Exception:
            symbol = settings.DEFAULT_CURRENCY_SYMBOL
    return f'{symbol}{amount:,.2f}'


@register.filter(name='datetimeformat')
def datetimeformat_filter(value, fmt='%b %d, %Y • %I:%M %p'):
    """Format a datetime object using a strftime-compatible format string.

    Usage:  {{ obj.created_at|datetimeformat }}
            {{ obj.created_at|datetimeformat:"%b %d, %Y" }}
    """
    if value is None:
        return ''
    if isinstance(value, str):
        return value
    try:
        return value.strftime(fmt)
    except Exception:
        return str(value)


@register.filter(name='replace')
def replace_filter(value, args):
    """Simple string replace filter.

    Usage:  {{ value|replace:"_: " }}  — replaces first arg with second.
    """
    try:
        old, new = args.split(':', 1)
        return str(value).replace(old, new)
    except (ValueError, AttributeError):
        return value


@register.filter(name='get_item')
def get_item_filter(dictionary, key):
    """Dictionary lookup filter: {{ my_dict|get_item:key }}"""
    if hasattr(dictionary, 'get'):
        return dictionary.get(key)
    return None
