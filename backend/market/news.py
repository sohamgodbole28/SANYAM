"""Indian market news ingestion + macro event-risk classification.

RSS feeds are fetched concurrently with hard timeouts. The pipeline NEVER lets
a news failure block signals: it falls back to the last cache and finally to
the simulator's headlines, clearly tagged. Event risk is deterministic and
news text is data, not instructions.
"""

from __future__ import annotations

import logging
import re
import threading
import time as _time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from typing import Any

import feedparser
import httpx
import pytz
from datetime import timezone

from backend.market.calendar import IST

log = logging.getLogger(__name__)

FEEDS = {
    "moneycontrol": "https://www.moneycontrol.com/rss/MCtopnews.xml",
    "economictimes": "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
    "livemint": "https://www.livemint.com/rss/markets",
    "business_standard": "https://www.business-standard.com/rss/markets-106.rss",
    "ndtv_profit": "https://feeds.feedburner.com/ndtvprofit-latest",
}

MARKET_KEYWORDS = re.compile(
    r"nifty|sensex|rbi|sebi|fii|dii|india vix|inflation|cpi|gdp|repo rate|"
    r"bank nifty|derivative|option|rupee|crude|fed|budget|expiry|hdfc|reliance|"
    r"icici|infosys|tcs|bajaj|itc|l&t|axis|kotak|sbi",
    re.IGNORECASE,
)

# High-impact scheduled events (India + globally relevant). Extend annually.
MACRO_EVENTS_2026: list[tuple[str, str, str]] = [
    ("2026-02-06", "RBI MPC Policy Decision", "RED"),
    ("2026-04-08", "RBI MPC Policy Decision", "RED"),
    ("2026-06-05", "RBI MPC Policy Decision", "RED"),
    ("2026-08-06", "RBI MPC Policy Decision", "RED"),
    ("2026-10-09", "RBI MPC Policy Decision", "RED"),
    ("2026-12-04", "RBI MPC Policy Decision", "RED"),
    ("2026-01-28", "US FOMC Decision", "AMBER"),
    ("2026-03-18", "US FOMC Decision", "AMBER"),
    ("2026-04-29", "US FOMC Decision", "AMBER"),
    ("2026-06-17", "US FOMC Decision", "AMBER"),
    ("2026-07-29", "US FOMC Decision", "AMBER"),
    ("2026-09-16", "US FOMC Decision", "AMBER"),
    ("2026-11-04", "US FOMC Decision", "AMBER"),
    ("2026-12-16", "US FOMC Decision", "AMBER"),
    ("2026-02-01", "Union Budget", "RED"),
    ("2026-01-12", "India CPI Inflation", "AMBER"),
    ("2026-02-12", "India CPI Inflation", "AMBER"),
    ("2026-03-12", "India CPI Inflation", "AMBER"),
    ("2026-04-13", "India CPI Inflation", "AMBER"),
    ("2026-05-12", "India CPI Inflation", "AMBER"),
    ("2026-06-12", "India CPI Inflation", "AMBER"),
    ("2026-07-13", "India CPI Inflation", "AMBER"),
    ("2026-08-12", "India CPI Inflation", "AMBER"),
    ("2026-09-14", "India CPI Inflation", "AMBER"),
    ("2026-10-12", "India CPI Inflation", "AMBER"),
    ("2026-11-12", "India CPI Inflation", "AMBER"),
    ("2026-12-14", "India CPI Inflation", "AMBER"),
]

NEGATIVE_WORDS = re.compile(r"fall|slide|crash|tumble|plunge|sell-off|selloff|weak|loss|downgrade|fear|worry|probe|penalty|ban|default|war|tariff", re.I)
POSITIVE_WORDS = re.compile(r"rise|rally|surge|gain|jump|record|strong|upgrade|buy|boost|optimism|recover|soar", re.I)

_lock = threading.Lock()
_cache: dict[str, Any] = {"items": [], "ts": 0.0}
_cache_lock = threading.Lock()


def _clean(text: str) -> str:
    text = re.sub(r"<[^>]+>", "", text or "")
    text = re.sub(r"\s+", " ", text)
    return text.strip()[:300]


def _sentiment(text: str) -> str:
    neg = len(NEGATIVE_WORDS.findall(text))
    pos = len(POSITIVE_WORDS.findall(text))
    if pos > neg + 1:
        return "positive"
    if neg > pos + 1:
        return "negative"
    return "neutral"


def _parse_feed(name: str, url: str) -> list[dict[str, Any]]:
    try:
        with httpx.Client(timeout=5.0, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0"}) as client:
            resp = client.get(url)
            resp.raise_for_status()
            parsed = feedparser.parse(resp.content)
        out = []
        for entry in parsed.entries[:20]:
            title = _clean(entry.get("title", ""))
            summary = _clean(entry.get("summary", ""))
            if not title or not MARKET_KEYWORDS.search(title + " " + summary):
                continue
            published = entry.get("published", "") or entry.get("updated", "")
            parsed_time = entry.get("published_parsed") or entry.get("updated_parsed")
            if parsed_time:
                try:
                    age_days = (datetime.now(timezone.utc) - datetime(*parsed_time[:6], tzinfo=timezone.utc)).total_seconds() / 86400
                    if age_days > 10:
                        continue
                except Exception:
                    pass
            out.append({
                "title": title,
                "summary": summary[:220],
                "source": name.replace("_", " ").title(),
                "link": entry.get("link", ""),
                "published": published,
                "sentiment": _sentiment(title + " " + summary),
                "impact": "high" if re.search(r"rbi|fed|budget|cpi|gdp|policy", title, re.I) else "medium",
                "category": "macro" if re.search(r"rbi|fed|budget|cpi|gdp|policy", title, re.I) else "markets",
            })
        return out
    except Exception as exc:
        log.info("news feed %s failed: %s", name, exc)
        return []


def fetch_news(force: bool = False, fallback: list[dict] | None = None) -> dict[str, Any]:
    now = _time.time()
    with _cache_lock:
        if not force and _cache["items"] and now - _cache["ts"] < 300:
            return {"items": _cache["items"], "source": _cache["source"], "fetched_at": _cache["fetched_at"]}
    items: list[dict] = []
    with ThreadPoolExecutor(max_workers=5) as pool:
        for result in pool.map(lambda kv: _parse_feed(*kv), FEEDS.items()):
            items.extend(result)
    seen = set()
    unique = []
    for item in items:
        key = item["title"].lower()[:80]
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    unique.sort(key=lambda x: x.get("published", ""), reverse=True)
    unique = unique[:30]
    if unique:
        result = {"items": unique, "source": "live_rss", "fetched_at": datetime.now(IST).isoformat()}
    else:
        result = {
            "items": fallback or [],
            "source": "fallback",
            "fetched_at": datetime.now(IST).isoformat(),
        }
    with _cache_lock:
        _cache.update({"items": result["items"], "ts": now, "source": result["source"], "fetched_at": result["fetched_at"]})
    return result


def upcoming_events(d: date | None = None, lookahead_days: int = 10) -> list[dict[str, Any]]:
    d = d or datetime.now(IST).date()
    out = []
    for iso, name, risk in MACRO_EVENTS_2026:
        ed = date.fromisoformat(iso)
        delta = (ed - d).days
        if -1 <= delta <= lookahead_days:
            out.append({"date": iso, "event": name, "risk": risk, "days_away": delta})
    return out


def event_risk(news: list[dict[str, Any]], vix: float | None, session: dict[str, Any], d: date | None = None) -> dict[str, Any]:
    """GREEN = clear, AMBER = half size, RED = no new trades."""
    d = d or datetime.now(IST).date()
    reasons: list[str] = []
    level = "GREEN"
    events = upcoming_events(d)
    for ev in events:
        if ev["days_away"] == 0 and ev["risk"] == "RED":
            level = "RED"
            reasons.append(f"{ev['event']} is scheduled today.")
        elif ev["days_away"] <= 1 and ev["risk"] == "RED":
            if level != "RED":
                level = "AMBER"
            reasons.append(f"{ev['event']} within 24h ({ev['date']}).")
        elif ev["risk"] == "AMBER" and ev["days_away"] == 0:
            if level == "GREEN":
                level = "AMBER"
            reasons.append(f"{ev['event']} today.")

    high_impact_negative = [n for n in news if n.get("impact") == "high" and n.get("sentiment") == "negative"]
    if high_impact_negative:
        if level == "GREEN":
            level = "AMBER"
        reasons.append(f"High-impact negative headline: {high_impact_negative[0]['title'][:90]}")

    if vix is not None and vix >= 22:
        level = "RED"
        reasons.append(f"India VIX at {vix:.1f} — panic/expansion regime.")
    elif vix is not None and vix >= 19 and level == "GREEN":
        level = "AMBER"
        reasons.append(f"India VIX elevated at {vix:.1f}.")

    if session.get("is_expiry_day") and vix is not None and vix >= 16 and level == "GREEN":
        level = "AMBER"
        reasons.append("Weekly expiry with elevated VIX — gamma/theta risk.")

    if not reasons:
        reasons.append("No scheduled high-impact event inside the window; news tone is contained.")

    return {
        "level": level,
        "label": {"GREEN": "Clear", "AMBER": "Reduce Size 50%", "RED": "No New Trades — Event Risk"}[level],
        "size_multiplier": {"GREEN": 1.0, "AMBER": 0.5, "RED": 0.0}[level],
        "reasons": reasons,
        "events": events[:6],
    }
