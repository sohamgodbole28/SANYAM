"""Assemble the single verified market snapshot consumed by the UI and agents."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from backend.market.calendar import IST, nifty_expiries, session_phase
from backend.market.news import event_risk, fetch_news
from backend.market.sentiment import market_sentiment
from backend.market.providers import market_service
from backend.quant import candles as candle_patterns
from backend.quant.indicators import compute_indicators
from backend.quant.microstructure import staleness_gate, vix_regime
from backend.quant.optionchain import analyze_chain
from backend.quant.pivots import aggregate_week, build_pivot_set, levels_in_band, nearest_level


def _bucket_time(ts: int, minutes: int) -> int:
    dt = datetime.fromtimestamp(ts, IST)
    day_start = dt.replace(hour=9, minute=15, second=0, microsecond=0)
    delta = max(int((dt - day_start).total_seconds() // 60), 0)
    bucket = delta // minutes
    return int(day_start.timestamp()) + bucket * minutes * 60


def resample(candles: list[dict], minutes: int) -> list[dict]:
    if minutes == 1:
        return candles
    buckets: dict[int, dict[str, Any]] = {}
    for c in candles:
        bt = _bucket_time(c["t"], minutes)
        b = buckets.get(bt)
        if b is None:
            buckets[bt] = {
                "t": bt,
                "time": datetime.fromtimestamp(bt, IST).strftime("%H:%M"),
                "o": c["o"], "h": c["h"], "l": c["l"], "c": c["c"], "v": c["v"],
                "bars": 1,
            }
        else:
            b["h"] = max(b["h"], c["h"])
            b["l"] = min(b["l"], c["l"])
            b["c"] = c["c"]
            b["v"] += c["v"]
            b["bars"] += 1
    return [buckets[k] for k in sorted(buckets)]


def weekly_ohlc(prior_week: list[dict], today: date) -> dict[str, float] | None:
    if not prior_week:
        return None
    # Use the last completed week (rows older than this week's Monday).
    monday = today.fromordinal(today.toordinal() - today.weekday())
    done = [d for d in prior_week if date.fromisoformat(d["date"]) < monday]
    return aggregate_week(done or prior_week[-5:])


_STALE_CACHE: tuple[float, str, dict[str, Any]] | None = None


def _latest_upstox_dataset_id() -> tuple[str | None, str]:
    """Find the newest imported upstox dataset without scanning every CSV."""
    import json as _json
    from backend.datasets.store import DATASETS_DIR
    try:
        dirs = sorted((p for p in DATASETS_DIR.iterdir() if p.is_dir()), key=lambda p: p.name, reverse=True)
    except Exception:
        return None, ""
    for p in dirs:
        try:
            meta = _json.loads((p / "meta.json").read_text())
        except Exception:
            continue
        if meta.get("source") == "upstox_1m":
            return p.name, str(meta.get("name") or meta.get("date") or p.name)
    return (dirs[0].name, dirs[0].name) if dirs else (None, "")


def _stale_dataset_snapshot(live_exc: Exception) -> dict[str, Any]:
    import copy as _copy
    import time as _time
    from backend.replay.dataset_session import DatasetSession
    global _STALE_CACHE
    now = datetime.now(IST)
    base = None
    if _STALE_CACHE and _time.time() - _STALE_CACHE[0] < 120.0:
        base = _copy.deepcopy(_STALE_CACHE[2])
    if base is None:
        dataset_id, label = _latest_upstox_dataset_id()
        if not dataset_id:
            raise RuntimeError("No live feed and no saved dataset available")
        sess = DatasetSession(dataset_id)
        snap = sess.snapshot(max(0, len(sess.candles) - 1))
        base = dict(snap)
        base["_fallback_label"] = label
        _STALE_CACHE = (_time.time(), dataset_id, _copy.deepcopy(base))
    snap = _copy.deepcopy(base)
    label = snap.pop("_fallback_label", "")
    meta = dict(snap.get("meta") or {})
    meta.update({
        "source": "stale_dataset",
        "source_label": f"STALE fallback · {label or 'last saved session'}",
        "simulated": False,
        "stale": True,
        "live_error": str(live_exc)[:280],
        "now_ist": now.isoformat(),
        "real_ist": now.isoformat(),
    })
    meta["feed_health"] = {
        "ok": False,
        "severity": "fail",
        "feed_label": "STALE · NO LIVE DATA",
        "reason": "Live feed unavailable (refresh the Upstox token in Settings → Data). Showing the last saved session; new entries are suppressed.",
        "spot_age_s": None,
        "chain_age_s": None,
    }
    snap["meta"] = meta
    snap["session"] = session_phase(now)
    snap["spot"] = {**(snap.get("spot") or {})}
    return snap


def build_snapshot(
    pivot_ref: str = "spot",
    scenario: str | None = None,
    include_news: bool = True,
    force: bool = False,
    sim_time: str | None = None,
) -> dict[str, Any]:
    try:
        raw = market_service.snapshot(scenario=scenario, force=force, sim_time=sim_time)
    except Exception as live_exc:
        # No live snapshot and no in-memory stale snapshot (e.g. fresh restart
        # with an expired Upstox token). Serve the latest imported session as a
        # clearly-marked STALE fallback so the terminal and autonomous loop keep
        # responding and every new entry is blocked by the feed-health gate.
        try:
            return _stale_dataset_snapshot(live_exc)
        except Exception:
            raise live_exc
    now = datetime.now(IST)
    if raw.get("source") != "simulated":
        try:
            from backend.market.feed_v3 import feed_v3
            raw = feed_v3.overlay_snapshot(raw)
        except Exception:
            pass
    if raw.get("source") == "simulated":
        # The simulator's clock is the displayed trade date (e.g. the last
        # completed session on a weekend). Use that for session/expiry logic so
        # theta, opening-range and expiry gates are coherent with the data.
        try:
            sim_dt = datetime.fromisoformat(raw.get("now_ist"))
            session = session_phase(sim_dt)
        except Exception:
            session = session_phase(now)
    else:
        session = raw.get("session") or session_phase(now)

    daily = raw.get("candles_1m") or []
    if daily:
        last_day = datetime.fromtimestamp(daily[-1]["t"], IST).date()
        daily = [c for c in daily if datetime.fromtimestamp(c["t"], IST).date() == last_day]
    trade_date = now.date()
    try:
        trade_date = date.fromisoformat(str(raw.get("trading_date") or ""))
    except Exception:
        trade_date = datetime.fromtimestamp(daily[-1]["t"], IST).date() if daily else now.date()
    tfs = {1: daily, 3: resample(daily, 3), 5: resample(daily, 5), 15: resample(daily, 15)}
    # Warm EMA/ADX/RSI/ATR with the previous session(s), exactly like a chart
    # that is already loaded before the open. VWAP/OR/volume stay session-only.
    history = raw.get("history_1m") or []
    if history and daily:
        first_t = daily[0]["t"]
        history = [c for c in history if c["t"] < first_t][-800:]
    warm_tfs = {
        tf: (resample(history, tf) + resample(daily, tf)) if history else data
        for tf, data in tfs.items()
    }
    indicators = {f"{tf}m": compute_indicators(data, tf) for tf, data in warm_tfs.items()}
    for tf, data in tfs.items():
        session_ind = compute_indicators(data, tf)
        for key in ("vwap", "opening_range", "volume_z"):
            indicators[f"{tf}m"][key] = session_ind.get(key)
        indicators[f"{tf}m"]["warmup_bars"] = len(warm_tfs[tf]) - len(data)
    # Nifty futures candles carry the real volume needed for VWAP/volume filters.
    fut_daily = raw.get("futures_candles") or []
    if fut_daily:
        try:
            last_fday = datetime.fromtimestamp(fut_daily[-1]["t"], IST).date()
            fut_daily = [c for c in fut_daily if datetime.fromtimestamp(c["t"], IST).date() == last_fday]
        except Exception:
            pass
    fut_tfs = {3: resample(fut_daily, 3), 5: resample(fut_daily, 5)} if fut_daily else {}
    fut_history = raw.get("futures_history_1m") or []
    if fut_history and fut_daily:
        first_ft = fut_daily[0]["t"]
        fut_history = [c for c in fut_history if c["t"] < first_ft][-800:]
    fut_warm = {
        tf: (resample(fut_history, tf) + data) if fut_history else data
        for tf, data in fut_tfs.items()
    }
    futures_indicators = {f"{tf}m": compute_indicators(data, tf) for tf, data in fut_warm.items()} if fut_tfs else {}
    for tf, data in fut_tfs.items():
        session_fut = compute_indicators(data, tf)
        for key in ("vwap", "opening_range", "volume_z"):
            futures_indicators[f"{tf}m"][key] = session_fut.get(key)
    patterns = {f"{tf}m": candle_patterns.scan(data[-60:], lookback=45) for tf, data in tfs.items()}
    # translate scan indices back to absolute indices for chart markers
    for tf, data in tfs.items():
        offset = max(0, len(data) - 60)
        for p in patterns[f"{tf}m"]:
            p["index"] = p["index"] + offset

    prior = raw.get("prior_session") or {}
    day_pivots = None
    if prior:
        day_pivots = build_pivot_set(prior["high"], prior["low"], prior["close"], "Previous Day")

    wk = weekly_ohlc(raw.get("prior_week") or [], now.date())
    weekly_pivots = build_pivot_set(wk["high"], wk["low"], wk["close"], "Previous Week") if wk else None
    prior_month = raw.get("prior_month") or {}
    mtf_levels = {
        "daily": {
            "high": (raw.get("prior_session") or {}).get("high"),
            "low": (raw.get("prior_session") or {}).get("low"),
            "label": "Previous Day",
        },
        "weekly": {
            "high": wk.get("high") if wk else None,
            "low": wk.get("low") if wk else None,
            "label": "Previous Week",
        },
        "monthly": {
            "high": prior_month.get("high"),
            "low": prior_month.get("low"),
            "label": "Previous Month",
        },
    }

    chain = analyze_chain(raw.get("option_chain") or {}, raw.get("spot"))
    reference_price = float(raw.get("futures") or raw.get("spot") or 0) if pivot_ref == "futures" else float(raw.get("spot") or 0)
    proximity = 22.0
    pivot_context = None
    if day_pivots:
        pivot_context = {
            "reference": pivot_ref,
            "reference_price": round(reference_price, 2),
            "nearest": nearest_level(reference_price, day_pivots["levels"]),
            "in_band": levels_in_band(reference_price, day_pivots["levels"], proximity),
            "band_points": proximity,
        }

    ts = raw.get("timestamps") or {}
    now_ts = now.timestamp()
    spot_age = max(0.0, now_ts - float(ts.get("spot") or now_ts))
    chain_age = max(0.0, now_ts - float(ts.get("option_chain") or now_ts)) if ts.get("option_chain") else None
    health = staleness_gate(spot_age, chain_age)
    if raw.get("stale"):
        health = {
            **health,
            "ok": False,
            "severity": "fail",
            "feed_label": "STALE · NO LIVE DATA",
            "reason": "Live feed failed. Showing the last real snapshot; new buy signals are suppressed.",
        }
    if raw.get("option_chain_synthetic"):
        health = {
            **health,
            "ok": False,
            "severity": "fail",
            "feed_label": "SYNTHETIC CHAIN",
            "reason": "Option chain is synthetic (NSE inaccessible); OI-based live buy signals are suppressed.",
        }
    if raw.get("source") == "simulated":
        health = {
            **health,
            "ok": True,
            "severity": "warn",
            "feed_label": "SIM FEED",
            "spot_age_s": 0.0,
            "chain_age_s": 0.0,
            "reason": "Deterministic simulator feed — full pipeline test mode, not live prices.",
        }

    news_items: list[dict] = []
    news_meta = {"source": "none", "fetched_at": None}
    if include_news:
        news = fetch_news(fallback=raw.get("news") or [])
        news_items = news.get("items") or []
        news_meta = {"source": news.get("source"), "fetched_at": news.get("fetched_at")}

    risk = event_risk(news_items, raw.get("vix"), session, trade_date)
    regime = vix_regime(raw.get("vix"), raw.get("vix_change_pct"))
    sentiment = market_sentiment({
        "news": {"items": news_items},
        "vix": {"level": raw.get("vix"), "regime": regime},
        "option_chain": {"pcr": chain.get("pcr"), "max_pain": chain.get("max_pain")},
        "spot": {"price": raw.get("spot")},
        "event_risk": risk,
    }, news_items)

    expiries = nifty_expiries(trade_date, 6)
    return {
        "meta": {
            "source": raw.get("source"),
            "source_label": raw.get("source_label"),
            "simulated": raw.get("source") == "simulated",
            "stale": bool(raw.get("stale")),
            "scenario": raw.get("scenario"),
            "now_ist": now.isoformat(),
            "real_ist": now.isoformat(),
            "trading_date": trade_date.isoformat(),
            "live_error": raw.get("live_error"),
            "feed_health": health,
            "feed_v3": raw.get("feed_v3") or {},
            "pivot_ref": pivot_ref,
        },
        "spot": {
            "price": raw.get("spot"),
            "change": raw.get("spot_change"),
            "change_pct": raw.get("spot_change_pct"),
            "open": raw.get("day_open"),
            "high": raw.get("day_high"),
            "low": raw.get("day_low"),
            "prev_close": raw.get("prev_close"),
        },
        "futures": {
            "price": raw.get("futures"),
            "change_pct": raw.get("futures_change_pct"),
            "basis": round(float(raw.get("futures") or 0) - float(raw.get("spot") or 0), 2),
            "source": "upstox_futures" if fut_tfs else "spot_proxy",
            "contract": raw.get("futures_contract"),
        },
        "futures_candles": {f"{tf}m": data for tf, data in fut_tfs.items()},
        "futures_indicators": futures_indicators,
        "vix": {
            "level": raw.get("vix"),
            "change_pct": raw.get("vix_change_pct"),
            "regime": regime,
        },
        "session": session,
        "expiry": raw.get("expiry"),
        "expiries": expiries,
        "candles": {f"{tf}m": data for tf, data in tfs.items()},
        "scalp_candles": {f"{tf}m": warm_tfs[tf] for tf in (1, 3, 5)},
        "indicators": indicators,
        "patterns": patterns,
        "pivots": {
            "day": day_pivots,
            "weekly": weekly_pivots,
            "context": pivot_context,
        },
        "mtf_levels": mtf_levels,
        "option_chain": chain,
        "news": {
            "items": news_items,
            "source": news_meta["source"],
            "fetched_at": news_meta["fetched_at"],
            "event_risk": risk,
        },
        "regime": regime,
        "event_risk": risk,
        "sentiment": sentiment,
        "warnings": _collect_warnings(raw, health, risk, session),
    }


def _collect_warnings(raw: dict, health: dict, risk: dict, session: dict) -> list[dict[str, Any]]:
    out = []
    if raw.get("source") == "simulated":
        out.append({"level": "info", "text": "Simulator active — deterministic demo data, not live NSE prices."})
    if raw.get("option_chain_synthetic"):
        out.append({"level": "warn", "text": "Synthetic option chain: OI analytics are illustrative; live entries are blocked."})
    if not health.get("ok"):
        out.append({"level": "error", "text": health.get("reason")})
    if risk.get("level") == "RED":
        out.append({"level": "error", "text": "Event-risk RED: no new trades."})
    elif risk.get("level") == "AMBER":
        out.append({"level": "warn", "text": "Event-risk AMBER: reduce size by 50%."})
    if session.get("theta_warning"):
        out.append({"level": "warn", "text": "Expiry-day theta/gamma guard active after 13:30 IST."})
    if session.get("phase") == "opening_range":
        out.append({"level": "warn", "text": "Opening-range chaos window: raw entries blocked unless alignment ≥ 85/100."})
    return out
