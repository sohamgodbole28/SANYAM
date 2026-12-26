"""Read-only Upstox market-data adapter.

This module never places orders. It only reads Nifty/VIX candles and the
option chain. Credentials live in the local settings store and are never
returned to the browser unmasked.
"""

from __future__ import annotations

import os
import time as _time
from datetime import date, datetime, timedelta
from typing import Any
from urllib.parse import quote, urlencode

import httpx

from backend.market.calendar import IST, nearest_expiry, previous_trading_day

BASE = "https://api.upstox.com"
NIFTY_KEY = "NSE_INDEX|Nifty 50"
VIX_KEY = "NSE_INDEX|India VIX"
TIMEOUT = 12.0
_HIST_CACHE: dict[str, tuple[float, list[dict[str, Any]]]] = {}
_EXPIRY_CACHE: dict[str, Any] = {"ts": 0.0, "date": "", "expiries": []}


class UpstoxError(RuntimeError):
    pass


def _settings() -> dict[str, Any]:
    try:
        from backend.store import get_settings
        return get_settings(redact=False)
    except Exception:
        return {}


def _clean(v: Any) -> str:
    s = str(v or "").strip()
    s = "".join(ch for ch in s if ch not in "\u2022\u00b7\u2023\u25e6\u25cf\u25aa").strip()
    if s.lower().startswith("bearer "):
        s = s[7:].strip()
    return s.strip().strip('"').strip("'").strip()


def config() -> dict[str, Any]:
    broker = (_settings().get("broker") or {})
    token = _clean(broker.get("access_token") or os.getenv("UPSTOX_ACCESS_TOKEN") or "")
    return {
        "token": token,
        "client_id": _clean(broker.get("api_key") or os.getenv("UPSTOX_API_KEY", "")),
        "client_secret": _clean(broker.get("api_secret") or os.getenv("UPSTOX_API_SECRET", "")),
        "redirect_uri": broker.get("redirect_uri") or os.getenv("UPSTOX_REDIRECT_URI", "http://localhost:8011/api/broker/upstox/callback"),
        "provider": broker.get("provider") or "none",
    }


def configured() -> bool:
    cfg = config()
    return cfg["provider"] == "upstox" and bool(cfg["token"])


def _headers(token: str | None = None) -> dict[str, str]:
    tok = token or config()["token"]
    if not tok:
        raise UpstoxError("Upstox access token is not configured.")
    return {
        "Authorization": f"Bearer {tok}",
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": "NiftySignal/1.0",
    }


def _get(path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    url = path if path.startswith("http") else f"{BASE}{path}"
    with httpx.Client(timeout=TIMEOUT, follow_redirects=True) as client:
        resp = client.get(url, params=params, headers=_headers())
    if resp.status_code >= 400:
        detail = (resp.text or "")[:300]
        raise UpstoxError(f"Upstox HTTP {resp.status_code}: {detail}")
    try:
        return resp.json()
    except Exception as exc:
        raise UpstoxError("Upstox returned non-JSON data.") from exc


def _candles(rows: list[list[Any]] | None) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for row in rows or []:
        if not isinstance(row, list) or len(row) < 6:
            continue
        try:
            ts = datetime.fromisoformat(str(row[0]))
            if ts.tzinfo is None:
                ts = IST.localize(ts)
            ts = ts.astimezone(IST)
            out.append({
                "t": int(ts.timestamp()),
                "time": ts.strftime("%H:%M"),
                "o": float(row[1]),
                "h": float(row[2]),
                "l": float(row[3]),
                "c": float(row[4]),
                "v": float(row[5] or 0),
            })
        except Exception:
            continue
    out.sort(key=lambda c: c["t"])
    return out


def _daily_rows(rows: list[list[Any]] | None) -> list[dict[str, Any]]:
    out = []
    for row in rows or []:
        if not isinstance(row, list) or len(row) < 5:
            continue
        try:
            d = date.fromisoformat(str(row[0])[:10])
            out.append({
                "date": d.isoformat(),
                "o": float(row[1]), "h": float(row[2]),
                "l": float(row[3]), "c": float(row[4]),
                "high": float(row[2]), "low": float(row[3]), "close": float(row[4]),
                "v": float(row[5] or 0) if len(row) > 5 else 0,
            })
        except Exception:
            continue
    out.sort(key=lambda r: r["date"])
    return out


def fetch_intraday_1m() -> list[dict[str, Any]]:
    key = quote(NIFTY_KEY, safe="")
    data = _get(f"/v3/historical-candle/intraday/{key}/minutes/1")
    return _candles(((data.get("data") or {}).get("candles")))


def fetch_historical_1m(d: date) -> list[dict[str, Any]]:
    iso = d.isoformat()
    hit = _HIST_CACHE.get(iso)
    if hit and _time.time() - hit[0] < 1800:
        return hit[1]
    key = quote(NIFTY_KEY, safe="")
    data = _get(f"/v3/historical-candle/{key}/minutes/1/{iso}/{iso}")
    out = _candles(((data.get("data") or {}).get("candles")))
    _HIST_CACHE[iso] = (_time.time(), out)
    return out


def fetch_daily(days: int = 45) -> list[dict[str, Any]]:
    key = quote(NIFTY_KEY, safe="")
    to_d = datetime.now(IST).date()
    from_d = to_d - timedelta(days=days)
    data = _get(f"/v3/historical-candle/{key}/days/1/{to_d.isoformat()}/{from_d.isoformat()}")
    return _daily_rows(((data.get("data") or {}).get("candles")))


def fetch_quote() -> dict[str, Any] | None:
    """Live/index quote, including the pre-open indicative price.

    The intraday candle endpoint has no regular-session candles before 09:15,
    so the last candle is the previous close. The market-quote endpoint updates
    during the NSE pre-open and is the correct source for the displayed price.
    """
    data = _get("/v2/market-quote/quotes", params={"instrument_key": NIFTY_KEY})
    rows = data.get("data") or {}
    for _, value in rows.items():
        try:
            last = float(value.get("last_price"))
        except (TypeError, ValueError):
            continue
        ohlc = value.get("ohlc") or {}
        return {
            "last_price": last,
            "net_change": float(value.get("net_change") or 0.0),
            "timestamp": value.get("timestamp"),
            "last_trade_time": value.get("last_trade_time"),
            "ohlc": {
                "open": float(ohlc.get("open") or last),
                "high": float(ohlc.get("high") or last),
                "low": float(ohlc.get("low") or last),
                "close": float(ohlc.get("close") or last),
            },
        }
    return None


def fetch_vix() -> tuple[float | None, float | None]:
    try:
        key = quote(VIX_KEY, safe="")
        data = _get(f"/v3/historical-candle/intraday/{key}/minutes/1")
        candles = _candles(((data.get("data") or {}).get("candles")))
        if candles:
            level = candles[-1]["c"]
            prev = candles[0]["o"] or level
            return round(level, 2), round((level - prev) / prev * 100, 2) if prev else None
    except Exception:
        pass
    try:
        key = quote(VIX_KEY, safe="")
        to_d = datetime.now(IST).date()
        from_d = to_d - timedelta(days=10)
        data = _get(f"/v3/historical-candle/{key}/days/1/{to_d.isoformat()}/{from_d.isoformat()}")
        rows = _daily_rows(((data.get("data") or {}).get("candles")))
        if len(rows) >= 2:
            level = rows[-1]["c"]
            prev = rows[-2]["c"] or level
            return round(level, 2), round((level - prev) / prev * 100, 2) if prev else None
    except Exception:
        pass
    return None, None


def fetch_vix_for_date(d: date) -> tuple[float | None, float | None]:
    try:
        key = quote(VIX_KEY, safe="")
        from_d = d - timedelta(days=12)
        data = _get(f"/v3/historical-candle/{key}/days/1/{d.isoformat()}/{from_d.isoformat()}")
        rows = _daily_rows(((data.get("data") or {}).get("candles")))
        rows = [r for r in rows if r["date"] <= d.isoformat()]
        if rows:
            level = rows[-1]["c"]
            prev = rows[-2]["c"] if len(rows) > 1 else level
            return round(level, 2), round((level - prev) / prev * 100, 2) if prev else None
    except Exception:
        pass
    return None, None


def _leg(obj: dict[str, Any] | None) -> dict[str, Any]:
    obj = obj or {}
    md = obj.get("market_data") or {}
    gk = obj.get("option_greeks") or {}
    oi = float(md.get("oi") or 0)
    prev_oi = float(md.get("prev_oi") or 0)
    ltp = float(md.get("ltp") or 0)
    close = float(md.get("close_price") or 0)
    bid = float(md.get("bid_price") or 0)
    ask = float(md.get("ask_price") or 0)
    if ask <= 0 and ltp > 0:
        ask = ltp
    if bid <= 0 and ltp > 0:
        bid = max(ltp - 0.05, 0.05)
    mid = (bid + ask) / 2 if bid and ask else ltp
    return {
        "instrument_key": obj.get("instrument_key"),
        "oi": int(oi), "chg_oi": int(oi - prev_oi), "prev_oi": int(prev_oi),
        "ltp": round(ltp, 2), "iv": round(float(gk.get("iv") or 0), 2),
        "volume": int(md.get("volume") or 0),
        "bid": round(bid, 2), "ask": round(ask, 2), "mid": round(mid, 2),
        "spread_pct": round((ask - bid) / mid * 100, 3) if mid > 0 and ask >= bid else 999.0,
        "bid_qty": int(md.get("bid_qty") or 0), "ask_qty": int(md.get("ask_qty") or 0),
        "change_pct": round((ltp - close) / close * 100, 2) if close else 0.0,
        "delta": round(float(gk.get("delta") or 0), 4),
        "gamma": round(float(gk.get("gamma") or 0), 6),
        "theta": round(float(gk.get("theta") or 0), 2),
    }


def fetch_option_expiries(max_age_s: int = 1800) -> list[str]:
    """Active NIFTY option expiries (YYYY-MM-DD), soonest first.

    The option-contract endpoint is authoritative; Upstox's `current_week` /
    `next_week` chain aliases can return an empty chain on expiry/holiday weeks.
    """
    now = _time.time()
    today = datetime.now(IST).date().isoformat()
    cached = _EXPIRY_CACHE.get("expiries") or []
    if (
        cached
        and _EXPIRY_CACHE.get("date") == today
        and now - float(_EXPIRY_CACHE.get("ts") or 0) < max_age_s
    ):
        return list(cached)
    data = _get("/v2/option/contract", params={"instrument_key": NIFTY_KEY})
    rows = data.get("data") or []
    exps = sorted({
        str(r.get("expiry") or "")[:10]
        for r in rows
        if r.get("expiry")
        and str(r.get("instrument_type") or "").upper() in {"CE", "PE"}
        and float(r.get("strike_price") or 0) > 0
    })
    upcoming = [e for e in exps if e >= today]
    if not upcoming:
        upcoming = exps
    if not upcoming:
        raise UpstoxError("Upstox option-contract endpoint returned no NIFTY expiries.")
    _EXPIRY_CACHE.update({"ts": now, "date": today, "expiries": upcoming})
    return list(upcoming)


def _option_expiry_candidates(expiry: str) -> list[str]:
    requested = str(expiry or "current_week").strip()
    if requested and len(requested) == 10 and requested[4] == "-":
        return [requested]
    try:
        upcoming = fetch_option_expiries()
    except Exception:
        upcoming = []
    if upcoming:
        if requested == "next_week" and len(upcoming) > 1:
            return upcoming[1:5] + upcoming[:1]
        return upcoming[:4]
    # If the contract endpoint itself failed, try calendar expiry + legacy aliases.
    candidates: list[str] = []
    try:
        near = nearest_expiry(datetime.now(IST).date())
        if near and near.get("date"):
            candidates.append(str(near["date"])[:10])
    except Exception:
        pass
    candidates.extend(["current_week", "next_week"])
    return candidates


def fetch_option_chain(expiry: str = "current_week") -> dict[str, Any]:
    candidates = _option_expiry_candidates(expiry)
    errors: list[str] = []
    for exp_query in candidates:
        try:
            data = _get("/v2/option/chain", params={
                "instrument_key": NIFTY_KEY,
                "expiry_date": exp_query,
            })
        except Exception as exc:
            errors.append(f"{exp_query}: {type(exc).__name__}: {exc}")
            continue
        rows = data.get("data") or []
        if not rows:
            errors.append(f"{exp_query}: empty option chain")
            continue
        strikes: dict[float, dict[str, Any]] = {}
        spot = 0.0
        exp = None
        for row in rows:
            strike = float(row.get("strike_price") or 0)
            if strike <= 0:
                continue
            spot = spot or float(row.get("underlying_spot_price") or 0)
            exp = exp or row.get("expiry")
            item = strikes.setdefault(strike, {"strike": strike, "ce": None, "pe": None})
            item["ce"] = _leg(row.get("call_options"))
            item["pe"] = _leg(row.get("put_options"))
        if len(strikes) < 5:
            errors.append(f"{exp_query}: incomplete option chain ({len(strikes)} strikes)")
            continue
        return {
            "expiry": exp,
            "expiries": [exp] if exp else [],
            "spot": spot,
            "strikes": sorted(strikes.values(), key=lambda s: s["strike"]),
            "source": "upstox",
        }
    detail = "; ".join(errors[-4:]) or "no expiry candidates"
    raise UpstoxError(f"Upstox returned an empty option chain ({detail}).")


def _prior_and_week(daily: list[dict[str, Any]], d: date) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    prior_rows = [r for r in daily if r["date"] < d.isoformat()]
    prior = None
    if prior_rows:
        last = prior_rows[-1]
        prior = {"date": last["date"], "high": last["h"], "low": last["l"], "close": last["c"]}
    # weekly_ohlc() expects a list of daily rows, not an aggregate.
    weekly = [r for r in daily if r["date"] < d.isoformat()][-10:]
    return prior, weekly


def _prior_month(daily: list[dict[str, Any]], d: date) -> dict[str, Any] | None:
    """Last fully completed calendar month's daily OHLC from the daily dump."""
    month_start = d.replace(day=1).isoformat()
    rows = [r for r in daily if r["date"] < month_start]
    if not rows:
        return None
    last_month = rows[-1]["date"][:7]
    group = [r for r in rows if str(r["date"])[:7] == last_month]
    if not group:
        return None
    return {
        "month": last_month,
        "high": max(float(r["h"]) for r in group),
        "low": min(float(r["l"]) for r in group),
        "close": float(group[-1]["c"]),
        "sessions": len(group),
    }


def live_snapshot() -> dict[str, Any]:
    """Return the same shape MarketService expects from its live path."""
    now = datetime.now(IST)
    data_date = now.date()
    candles = fetch_intraday_1m()
    last_candle_date = None
    if candles:
        try:
            last_candle_date = datetime.fromtimestamp(candles[-1]["t"], IST).date()
        except Exception:
            last_candle_date = None
    if not candles or last_candle_date != now.date():
        # Weekend / holiday / pre-open: the intraday endpoint has no regular
        # session for today. Use the latest completed session for chart context.
        data_date = previous_trading_day(now.date())
        candles = fetch_historical_1m(data_date)
        if not candles:
            # The Upstox historical endpoint can lag the just-finished session
            # (e.g. around midnight). Fall back to the saved dataset for that
            # date so pre-market never breaks with no data.
            try:
                from backend.datasets.store import list_datasets, load_dataset
                candidates = [x for x in list_datasets() if str(x.get("date")) == data_date.isoformat()]
                candidates.sort(key=lambda x: 0 if "upstox" in str(x.get("source")) else 1)
                if candidates:
                    candles = sorted(load_dataset(candidates[0]["id"]).get("candles") or [], key=lambda c: c["t"])
            except Exception as exc:
                _ = exc
        if not candles:
            raise UpstoxError("Upstox returned no Nifty candles for today or the previous session.")
    # Early in the session there may be only 1–4 completed 1-minute candles.
    # Do not replace them with yesterday's session just because the list is short.

    quote = None
    try:
        quote = fetch_quote()
    except Exception as exc:
        _ = exc

    # Pre-open has no regular-session candles, but the quote endpoint already
    # publishes the indicative index price. Prefer it whenever it is for a newer
    # date than the candle set, and keep the candle timestamp otherwise.
    candle_date = None
    try:
        candle_date = datetime.fromtimestamp(candles[-1]["t"], IST).date()
    except Exception:
        candle_date = None
    quote_dt = None
    if quote and quote.get("timestamp"):
        try:
            quote_dt = datetime.fromisoformat(str(quote["timestamp"])).astimezone(IST)
        except Exception:
            quote_dt = None
    if quote_dt is not None and (candle_date is None or quote_dt.date() >= candle_date):
        data_date = quote_dt.date()
    elif candle_date is not None:
        data_date = candle_date

    daily = fetch_daily(70)
    prior, weekly = _prior_and_week(daily, data_date)
    prior_month = _prior_month(daily, data_date)
    vix, vix_change = fetch_vix_for_date(data_date)
    if vix is None:
        vix, vix_change = fetch_vix()
    chain = fetch_option_chain("current_week")
    spot = float(quote["last_price"]) if quote and quote.get("last_price") else float(candles[-1]["c"])
    fut_snap: dict[str, Any] = {}
    try:
        from backend.market import futures as futures_client
        fut_snap = futures_client.snapshot()
    except Exception as exc:
        _ = exc
    history: list[dict[str, Any]] = []
    try:
        history = fetch_historical_1m(previous_trading_day(data_date))
    except Exception as exc:
        _ = exc
    return {
        "candles": candles,
        "history_1m": history,
        "futures_candles": fut_snap.get("candles") or [],
        "futures_history_1m": fut_snap.get("history") or [],
        "futures_contract": fut_snap.get("contract"),
        "futures_price": fut_snap.get("price"),
        "spot": spot,
        "prior": prior,
        "weekly": weekly,
        "prior_month": prior_month,
        "vix": vix,
        "vix_change_pct": vix_change,
        "option_chain": chain,
        "quote": quote,
        "quote_ts": int(quote_dt.timestamp()) if quote_dt else None,
        "source": "upstox",
        "data_date": data_date.isoformat(),
    }


def historical_snapshot(d: date) -> dict[str, Any]:
    # The historical endpoint does not serve the current session; use the
    # intraday endpoint for today so the day can be imported after the close.
    if d == datetime.now(IST).date():
        try:
            candles = fetch_intraday_1m()
        except Exception:
            candles = []
        if len(candles) < 30:
            candles = fetch_historical_1m(d)
    else:
        candles = fetch_historical_1m(d)
    if len(candles) < 30:
        raise UpstoxError(f"Upstox has no 1-minute Nifty candles for {d}.")
    daily = fetch_daily(max(70, (datetime.now(IST).date() - d).days + 15))
    prior, weekly = _prior_and_week(daily, d)
    prior_month = _prior_month(daily, d)
    vix, vix_change = fetch_vix_for_date(d)
    return {
        "candles": candles,
        "prior": prior,
        "prior_week": weekly,
        "prior_month": prior_month,
        "vix": vix,
        "vix_change_pct": vix_change,
    }


def test_connection() -> dict[str, Any]:
    cfg = config()
    if not cfg["token"]:
        return {"ok": False, "error": "No Upstox access token configured."}
    started = _time.perf_counter()
    try:
        data = _get("/v2/user/profile")
        prof = (data.get("data") or {})
        quote_data = _get("/v2/market-quote/ltp", params={"instrument_key": NIFTY_KEY})
        ltp = None
        rows = quote_data.get("data") or {}
        for _, value in rows.items():
            ltp = value.get("last_price")
            break
        return {
            "ok": True,
            "http_status": 200,
            "latency_ms": round((_time.perf_counter() - started) * 1000, 1),
            "user": prof.get("user_name") or prof.get("user_id") or "Upstox user",
            "ltp": ltp,
            "note": "Read-only market data. No orders are placed.",
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc), "latency_ms": round((_time.perf_counter() - started) * 1000, 1)}


def authorization_url(state: str) -> str:
    cfg = config()
    if not cfg["client_id"]:
        raise UpstoxError("Upstox API key is not configured.")
    params = {
        "response_type": "code",
        "client_id": cfg["client_id"],
        "redirect_uri": cfg["redirect_uri"],
        "state": state,
    }
    return f"{BASE}/v2/login/authorization/dialog?{urlencode(params)}"


def exchange_code(code: str) -> dict[str, Any]:
    cfg = config()
    if not (cfg["client_id"] and cfg["client_secret"] and cfg["redirect_uri"]):
        raise UpstoxError("Upstox API key, secret and redirect URI are required.")
    data = {
        "code": code,
        "client_id": cfg["client_id"],
        "client_secret": cfg["client_secret"],
        "redirect_uri": cfg["redirect_uri"],
        "grant_type": "authorization_code",
    }
    with httpx.Client(timeout=TIMEOUT) as client:
        resp = client.post(
            f"{BASE}/v2/login/authorization/token",
            data=data,
            headers={"Accept": "application/json", "Content-Type": "application/x-www-form-urlencoded"},
        )
    if resp.status_code >= 400:
        raise UpstoxError(f"Upstox token exchange failed: HTTP {resp.status_code} {resp.text[:200]}")
    return resp.json()


def token_expiry() -> str:
    now = datetime.now(IST)
    nxt = now.replace(hour=3, minute=30, second=0, microsecond=0)
    if now >= nxt:
        nxt += timedelta(days=1)
    return nxt.isoformat()
