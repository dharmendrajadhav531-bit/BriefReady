"""Currency and datetime localization helpers for BriefReady (India-first).

All currency values are formatted with the appropriate currency symbol and
locale-aware grouping. Datetimes stored in UTC are converted to Asia/Kolkata
(IST) for display throughout the UI.

Python 3.9+ ships `zoneinfo`; `tzdata` is declared for environments such as
Windows where the operating system may not provide an IANA timezone database.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
UTC = timezone.utc

DEFAULT_CURRENCY = "INR"
SUPPORTED_CURRENCIES = ("INR", "USD", "EUR", "GBP")

CURRENCY_SYMBOLS: dict[str, str] = {
    "INR": "₹",
    "USD": "$",
    "EUR": "€",
    "GBP": "£",
}


def _indian_grouping(value: int) -> str:
    """Format a non-negative integer using Indian lakhs/crores grouping.

    Indian numbering: 1,00,000 (one lakh), 1,00,00,000 (one crore).
    The least significant group has three digits; all higher groups have two.
    """
    if value < 1000:
        return str(value)
    last_three = value % 1000
    prefix = str(value // 1000)
    groups: list[str] = []
    while len(prefix) > 2:
        groups.insert(0, prefix[-2:])
        prefix = prefix[:-2]
    groups.insert(0, prefix)
    groups.append(f"{last_three:03d}")
    return ",".join(groups)


def format_currency(amount: float | int | None, currency: str = DEFAULT_CURRENCY) -> str:
    """Format a monetary amount with currency symbol and Indian grouping for INR.

    Always returns a two-decimal string prefixed by the currency symbol.
    Negative amounts are rendered as zero (defensive, amounts should never be
    negative in this domain).
    """
    try:
        amount = float(amount or 0)
    except (TypeError, ValueError):
        amount = 0.0
    if amount < 0:
        amount = 0.0

    symbol = CURRENCY_SYMBOLS.get(currency.upper(), currency.upper())
    abs_amount = abs(amount)
    whole = int(abs_amount)
    decimals = int(round((abs_amount - whole) * 100))
    if decimals == 100:
        whole += 1
        decimals = 0

    if currency.upper() == "INR":
        grouped = _indian_grouping(whole)
    else:
        grouped = f"{whole:,}"
    return f"{symbol}{grouped}.{decimals:02d}"


def now_ist() -> datetime:
    """Return the current time in Asia/Kolkata (IST)."""
    return datetime.now(IST)


def now_ist_iso() -> str:
    """Return the current IST time as an ISO-8601 string."""
    return now_ist().isoformat()


def format_ist(value: Any, fmt: str = "%d-%m-%Y, %I:%M %p") -> str:
    """Format a stored UTC datetime string as an IST timestamp.

    Accepts a SQLite TEXT datetime (e.g. ``'2024-01-15 14:30:00'``) or any
    datetime-ish value. Unparseable values are returned as-is.
    """
    if value is None:
        return ""
    text = str(value).strip()
    if not text:
        return ""
    try:
        # SQLite stores 'YYYY-MM-DD HH:MM:SS'; treat as UTC.
        dt = datetime.strptime(text, "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC)
    except ValueError:
        try:
            dt = datetime.fromisoformat(text)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=UTC)
        except ValueError:
            return text
    ist_dt = dt.astimezone(IST)
    return ist_dt.strftime(fmt)


def format_ist_date(value: Any) -> str:
    """Format a stored UTC datetime as an IST calendar date."""
    return format_ist(value, fmt="%d-%m-%Y")


def is_supported_currency(currency: str | None) -> bool:
    return (currency or "").strip().upper() in SUPPORTED_CURRENCIES


def normalize_currency(currency: str | None = None) -> str:
    """Return an uppercase supported currency, falling back to DEFAULT_CURRENCY."""
    if currency and is_supported_currency(currency):
        return str(currency).strip().upper()
    return DEFAULT_CURRENCY
