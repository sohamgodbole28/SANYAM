"""IST market calendar: sessions, holidays, weekly/monthly Nifty expiries.

Nifty weekly options expire on Tuesday (NSE moved the Nifty weekly expiry from
Thursday to Tuesday in September 2025). Monthly contracts expire on the last
Tuesday of the month. The holiday list is intentionally explicit and easy to
update when NSE publishes the annual circular.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any

import pytz

IST = pytz.timezone("Asia/Kolkata")

NSE_HOLIDAYS: set[date] = {
    # 2025
    date(2025, 2, 26), date(2025, 3, 14), date(2025, 3, 31),
    date(2025, 4, 10), date(2025, 4, 14), date(2025, 4, 18),
    date(2025, 5, 1), date(2025, 8, 15), date(2025, 8, 27),
    date(2025, 10, 1), date(2025, 10, 2), date(2025, 10, 21),
    date(2025, 10, 22), date(2025, 11, 5), date(2025, 12, 25),
    # 2026 (NSE circular dates; verify annually)
    date(2026, 1, 26), date(2026, 3, 3), date(2026, 3, 20),
    date(2026, 4, 3), date(2026, 4, 14), date(2026, 5, 1),
    date(2026, 8, 15), date(2026, 9, 14), date(2026, 10, 2),
    date(2026, 10, 20), date(2026, 10, 21), date(2026, 11, 24),
    date(2026, 12, 25),
}

MARKET_OPEN = time(9, 15)
MARKET_CLOSE = time(15, 30)
PRE_OPEN = time(9, 0)


def now_ist() -> datetime:
    return datetime.now(IST)


def is_trading_day(d: date | None = None) -> bool:
    d = d or now_ist().date()
    return d.weekday() < 5 and d not in NSE_HOLIDAYS


def previous_trading_day(d: date | None = None) -> date:
    d = d or now_ist().date()
    cur = d - timedelta(days=1)
    while not is_trading_day(cur):
        cur -= timedelta(days=1)
    return cur


def next_trading_day(d: date | None = None) -> date:
    d = d or now_ist().date()
    cur = d + timedelta(days=1)
    while not is_trading_day(cur):
        cur += timedelta(days=1)
    return cur


def last_tuesday_of_month(d: date) -> date:
    nxt = date(d.year + (d.month == 12), (d.month % 12) + 1, 1)
    cur = nxt - timedelta(days=1)
    while cur.weekday() != 1:  # Tuesday
        cur -= timedelta(days=1)
    return cur


def nifty_expiries(d: date | None = None, count: int = 6) -> list[dict[str, Any]]:
    """Return upcoming Nifty expiries, nearest first."""
    d = d or now_ist().date()
    out: list[dict[str, Any]] = []
    cur = d
    while len(out) < count:
        if cur.weekday() == 1 and is_trading_day(cur):
            monthly = cur == last_tuesday_of_month(cur)
            out.append({
                "date": cur.isoformat(),
                "kind": "monthly" if monthly else "weekly",
                "label": cur.strftime("%d %b %Y"),
            })
        cur += timedelta(days=1)
    return out


def nearest_expiry(d: date | None = None) -> dict[str, Any]:
    return nifty_expiries(d, 1)[0]


def is_expiry_day(d: date | None = None) -> bool:
    d = d or now_ist().date()
    return is_trading_day(d) and d.weekday() == 1


def session_phase(dt: datetime | None = None) -> dict[str, Any]:
    """Describe the current session phase, including opening-range and chop."""
    dt = dt or now_ist()
    if dt.tzinfo is None:
        dt = IST.localize(dt)
    else:
        # Normalise pytz LMT offsets (+05:53) that arise from replace(tzinfo=...).
        dt = dt.astimezone(IST)
    local_date = dt.date()
    trading = is_trading_day(local_date)
    t = dt.time()

    if not trading:
        phase, label = "closed", "Market Closed"
    elif t < PRE_OPEN:
        phase, label = "pre_open_wait", "Pre-Open Wait"
    elif t < MARKET_OPEN:
        phase, label = "pre_open", "Pre-Open"
    elif t < time(9, 30):
        phase, label = "opening_range", "Opening Range (High Volatility)"
    elif t < time(11, 30):
        phase, label = "trend_window", "Prime Trend Window"
    elif t < time(13, 30):
        phase, label = "midday_chop", "Midday Chop"
    elif t < time(14, 45):
        phase, label = "afternoon", "Afternoon Trend"
    elif t <= MARKET_CLOSE:
        phase, label = "closing", "Closing Hour"
    else:
        phase, label = "post_market", "Post Market"

    expiry = is_expiry_day(local_date)
    minutes_to_close = None
    if trading:
        close_dt = IST.localize(datetime.combine(local_date, MARKET_CLOSE))
        minutes_to_close = max(0, int((close_dt - dt).total_seconds() // 60))

    return {
        "phase": phase,
        "label": label,
        "is_trading_day": trading,
        "is_expiry_day": expiry,
        "expiry_kind": ("monthly" if local_date == last_tuesday_of_month(local_date) else "weekly") if expiry else None,
        "minutes_to_close": minutes_to_close,
        "ist_time": dt.strftime("%H:%M:%S"),
        "ist_date": local_date.isoformat(),
        "market_open": trading and MARKET_OPEN <= t <= MARKET_CLOSE,
        "theta_warning": expiry and t >= time(13, 30),
    }
