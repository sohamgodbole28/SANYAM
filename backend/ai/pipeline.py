"""Streamlined LangGraph-style multi-agent pipeline.

Nodes:
    quant_oi_audit  (deep model)   -- pivot/pattern/trend/OI review
    news_macro      (fast model)   -- headline + event-risk review
    risk_gate       (deterministic) -- non-bypassable budget/liquidity/staleness gate
    synthesize      (deterministic) -- merge, ground numerals, emit signal card

The AI can CONFIRM, DOWNGRADE or VETO (WAIT). It cannot raise size, change the
strike, invent a price, or override a deterministic risk block.
"""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Any, Awaitable, Callable

from backend.ai.providers import ProviderError, chat_completion, extract_json, resolve
from backend.quant.engine import scan_summary

log = logging.getLogger(__name__)

Emit = Callable[[dict[str, Any]], Awaitable[None]]


def _compact(obj: Any, depth: int = 0) -> Any:
    """Trim giant arrays (chain strikes/candles) before prompting."""
    if depth > 5:
        return "…"
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k in {"strikes", "candles", "candidates", "evaluated_strikes", "items"} and isinstance(v, list):
                out[k] = f"[{len(v)} items omitted]"
            elif k in {"payload"}:
                continue
            else:
                out[k] = _compact(v, depth + 1)
        return out
    if isinstance(obj, list):
        return [_compact(x, depth + 1) for x in obj[:8]]
    return obj


def _allowed_numbers(obj: Any, out: set[float] | None = None) -> set[float]:
    out = out if out is not None else set()
    if isinstance(obj, (int, float)) and not isinstance(obj, bool):
        out.add(round(float(obj), 2))
        out.add(round(float(obj), 0))
    elif isinstance(obj, str):
        for m in re.findall(r"-?\d[\d,]*(?:\.\d+)?", obj):
            try:
                out.add(round(float(m.replace(",", "")), 2))
            except ValueError:
                pass
    elif isinstance(obj, dict):
        for v in obj.values():
            _allowed_numbers(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _allowed_numbers(v, out)
    return out


def _check_grounding(text: str, allowed: set[float]) -> list[str]:
    """Flag invented price-like numbers (>100) that are not in the snapshot."""
    bad: list[str] = []
    if not text:
        return bad
    for match in re.findall(r"-?\d[\d,]*(?:\.\d+)?", text):
        raw = match.replace(",", "")
        try:
            value = float(raw)
        except ValueError:
            continue
        if abs(value) <= 100 or 2020 <= value <= 2035:
            continue
        if any(abs(value - a) <= max(2.0, abs(a) * 0.001) for a in allowed if a is not None):
            continue
        bad.append(match)
    return bad[:6]


QUANT_SYSTEM = """You are the Quant & Open-Interest Auditor on an Indian Nifty 50 options desk.
You receive ONLY verified, pre-computed numbers from a deterministic engine.
Hard rules:
1. Never invent or alter a price, strike, premium, pivot, OI number, lot count, stop or target. Use only values present in the payload.
2. The engine already selected the contract. You may CONFIRM, DOWNGRADE or WAIT, and adjust confidence by at most ±10.
3. Be a skeptic: check for late entry, stop inside ATR noise, contradictory OI, target too close to friction, and regime mismatch.
4. Write exactly 3 concise rationale bullets, each referencing a number from the payload.
5. If the action is NO_TRADE, verdict must be WAIT.
6. Return compact JSON only:
{"verdict":"CONFIRM|DOWNGRADE|WAIT","confidence_adjustment":0,"rationale":["...","...","..."],"invalidation":"...","key_risk":"...","late_entry":false,"stop_quality":"ok|tight|wide","contract_ok":true}
"""

NEWS_SYSTEM = """You are the Macro & News Sentiment Agent for an Indian intraday Nifty options desk.
You receive verified headlines, India VIX, session phase and a deterministic event-risk level.
Rules:
1. Classify event risk: GREEN (clear), AMBER (reduce size 50%), RED (no new trades).
2. You may ESCALATE risk (GREEN->AMBER->RED) but never de-escalate below the deterministic level.
3. Reference only supplied headlines/numbers. Do not invent data. If headlines are empty, say so.
4. Return compact JSON only:
{"risk":"GREEN|AMBER|RED","note":"one sentence","drivers":["...","..."],"confidence_adjustment":0}
"""


def _quant_prompt(snap: dict, signal: dict, digest: dict) -> str:
    payload = {
        "verified_market": digest,
        "signal": {
            "action": signal.get("action"),
            "confidence": signal.get("confidence"),
            "setup": (signal.get("setup") or {}).get("name"),
            "setup_logic": (signal.get("setup") or {}).get("logic"),
            "trigger": (signal.get("setup") or {}).get("trigger_level"),
            "targets": (signal.get("setup") or {}).get("targets"),
            "score_parts": signal.get("confidence_breakdown") or (signal.get("setup") or {}).get("parts"),
            "contract": signal.get("contract"),
            "entry_zone": signal.get("entry_zone"),
            "target": (signal.get("contract") or {}).get("target"),
            "stop_loss": (signal.get("contract") or {}).get("stop_loss"),
            "warnings": signal.get("warnings"),
            "no_trade_reasons": signal.get("no_trade_reasons"),
            "constraints": signal.get("constraints"),
        },
        "pivots": ((snap.get("pivots") or {}).get("day") or {}).get("fib"),
        "pivot_context": (snap.get("pivots") or {}).get("context"),
        "walls": ((snap.get("option_chain") or {}).get("walls")),
        "quadrants": ((snap.get("option_chain") or {}).get("quadrants") or {}).get("counts"),
        "skew": (snap.get("option_chain") or {}).get("skew"),
        "event_risk": snap.get("event_risk"),
        "sentiment": snap.get("sentiment"),
        "htf_context": {
            "ema_15m": ((snap.get("indicators") or {}).get("15m") or {}).get("ema_alignment"),
            "rsi_15m": ((snap.get("indicators") or {}).get("15m") or {}).get("rsi14"),
            "confluence": signal.get("confluence"),
        },
        "feed": (snap.get("meta") or {}).get("feed_health"),
    }
    return "Audit this Nifty setup. Verified payload:\n" + _json(payload)


def _news_prompt(snap: dict, signal: dict) -> str:
    news = (snap.get("news") or {}).get("items") or []
    payload = {
        "headlines": [{"title": n.get("title"), "source": n.get("source"), "sentiment": n.get("sentiment"),
                       "impact": n.get("impact"), "published": n.get("published")} for n in news[:10]],
        "vix": snap.get("vix"),
        "session": snap.get("session"),
        "deterministic_event_risk": snap.get("event_risk"),
        "deterministic_sentiment": snap.get("sentiment"),
        "confluence": signal.get("confluence"),
        "upcoming_events": ((snap.get("event_risk") or {}).get("events") or []),
        "signal_action": signal.get("action"),
        "source": (snap.get("meta") or {}).get("source"),
    }
    return "Classify event risk for this Nifty session. Payload:\n" + _json(payload)


def _json(obj: Any) -> str:
    import json
    return json.dumps(_compact(obj), separators=(",", ":"), default=str)


def _available(cfg: dict[str, Any]) -> tuple[bool, str]:
    try:
        resolve(cfg)
        return True, "ready"
    except ProviderError as exc:
        return False, str(exc)


async def _call_role(
    role_cfg: dict[str, Any],
    system: str,
    prompt: str,
    emit: Emit,
    node: str,
    alt_cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    await emit({"event": "node_start", "node": node, "message": f"{node} thinking…"})
    try:
        result = await chat_completion(role_cfg, system, prompt, json_mode=True, timeout=45.0)
        parsed = extract_json(result.get("text") or "")
        if parsed is None:
            raise ValueError("Model returned non-JSON output")
        await emit({"event": "node_done", "node": node, "latency_ms": result["latency_ms"],
                    "model": result["model"], "provider": result["provider_name"]})
        return {"ok": True, "data": parsed, "meta": result}
    except Exception as exc:
        log.warning("%s failed: %s", node, exc)
        if isinstance(exc, ValueError):
            # Reasoning models occasionally spend the whole completion budget
            # on hidden reasoning and return an empty content field. Retry once
            # with a stricter JSON-only instruction before falling back.
            try:
                await emit({"event": "node_retry", "node": node, "message": "Retrying JSON-only response."})
                retry_prompt = prompt + "\n\nIMPORTANT: return ONLY the compact JSON object. No prose, no markdown, no code fences."
                result = await chat_completion(role_cfg, system, retry_prompt, json_mode=True, timeout=70.0)
                parsed = extract_json(result.get("text") or "")
                if parsed:
                    await emit({"event": "node_done", "node": node, "latency_ms": result["latency_ms"],
                                "model": result["model"], "provider": result["provider_name"], "retried": True})
                    return {"ok": True, "data": parsed, "meta": result, "retried": True}
            except Exception as retry_exc:
                log.warning("%s retry failed: %s", node, retry_exc)
        if alt_cfg:
            try:
                await emit({"event": "node_fallback", "node": node, "message": f"Primary failed, trying fallback model."})
                result = await chat_completion(alt_cfg, system, prompt, json_mode=True, timeout=40.0)
                parsed = extract_json(result.get("text") or "")
                if parsed:
                    await emit({"event": "node_done", "node": node, "latency_ms": result["latency_ms"],
                                "model": result["model"], "provider": result["provider_name"], "fallback": True})
                    return {"ok": True, "data": parsed, "meta": result, "fallback": True}
            except Exception as exc2:
                log.warning("%s fallback failed: %s", node, exc2)
                await emit({"event": "node_error", "node": node, "message": str(exc2)[:200]})
                return {"ok": False, "error": f"{type(exc).__name__}: {exc}", "fallback_error": str(exc2)[:300]}
        await emit({"event": "node_error", "node": node, "message": str(exc)[:200]})
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


def _risk_gate(snap: dict, signal: dict, daily_locked: bool, daily_lock_reason: str | None = None) -> dict[str, Any]:
    blocking: list[str] = []
    warnings: list[str] = []
    checks: list[dict[str, Any]] = []

    def check(name: str, ok: bool, detail: str, blocking_gate: bool = True) -> None:
        checks.append({"name": name, "ok": ok, "detail": detail})
        if not ok:
            if blocking_gate:
                blocking.append(detail)
            else:
                warnings.append(detail)

    risk = (snap.get("event_risk") or {}).get("level", "GREEN")
    check("event_risk", risk != "RED", f"Event risk is {risk}.", blocking_gate=True)
    health = (snap.get("meta") or {}).get("feed_health") or {}
    simulated = bool((snap.get("meta") or {}).get("simulated"))
    check("feed_freshness", bool(health.get("ok")) or simulated,
          health.get("reason") or "Feed freshness unknown.", blocking_gate=not simulated)
    check("daily_circuit_breaker", not daily_locked,
          (daily_lock_reason or "Daily trading lock is active.") if daily_locked else "Daily circuit breaker clear.")

    contract = signal.get("contract") or {}
    if contract:
        spread = float(contract.get("spread_pct") or 0)
        max_spread = float((signal.get("constraints") or {}).get("max_spread_pct") or 1.5)
        check("bid_ask_spread", spread <= max_spread,
              f"Option spread {spread:.2f}% vs gate {max_spread:.1f}%.", blocking_gate=True)
        friction = float(((contract.get("friction") or {}).get("pct")) or 0)
        check("charge_friction", friction <= 1.5,
              f"Round-trip friction {friction:.2f}% of deployed premium.", blocking_gate=False)
        target = contract.get("target") or {}
        sl = contract.get("stop_loss") or {}
        rr = float(target.get("net_profit") or 0) / max(float(contract.get("max_loss") or 1), 1)
        check("reward_risk", rr >= 1.0,
              f"Net reward/risk {rr:.2f} (target ₹{target.get('net_profit')} vs max loss ₹{contract.get('max_loss')}).",
              blocking_gate=True)
        if 1.0 <= rr < 1.15:
            warnings.append(f"Marginal net reward/risk {rr:.2f}; prefer a retest or a closer target.")
        check("positive_sizing", int(contract.get("lots") or 0) >= 1,
              f"Sizing produced {contract.get('lots')} lot(s).", blocking_gate=True)
        theta = contract.get("expiry_check") or {}
        check("expiry_guard", bool(theta.get("ok", True)), theta.get("reason") or "Expiry guard clear.", blocking_gate=True)
    else:
        warnings.append("No executable contract — risk gate is moot.")

    # Hard session rule: opening range requires an exceptional score.
    session = snap.get("session") or {}
    if session.get("phase") == "opening_range" and signal.get("action", "").startswith("BUY"):
        check("opening_range", int(signal.get("confidence") or 0) >= 85,
              "Opening-range entries need ≥85/100 alignment.", blocking_gate=True)

    return {"blocking": blocking, "warnings": warnings, "checks": checks,
            "passed": not blocking}


async def run_pipeline(
    snap: dict,
    signal: dict,
    ai_settings: dict[str, Any],
    daily_locked: bool = False,
    daily_lock_reason: str | None = None,
    emit: Emit | None = None,
) -> dict[str, Any]:
    async def noop(_: dict[str, Any]) -> None:
        return None

    emit = emit or noop
    digest = scan_summary(snap, signal)
    original_confidence = int(signal.get("confidence") or 0)
    original_action = signal.get("action")

    quant_cfg = ai_settings.get("deep") or {}
    news_cfg = ai_settings.get("fast") or {}
    quant_ok, quant_why = _available(quant_cfg)
    news_ok, news_why = _available(news_cfg)
    fallback = bool(ai_settings.get("fallback_to_fast", True))

    ai_result: dict[str, Any] = {
        "enabled": bool(ai_settings.get("enabled", True)) and (quant_ok or news_ok),
        "provider_deep": quant_cfg.get("provider"),
        "model_deep": quant_cfg.get("model"),
        "provider_fast": news_cfg.get("provider"),
        "model_fast": news_cfg.get("model"),
        "nodes": [],
        "grounded": True,
        "veto": False,
        "warnings": [],
    }

    if not ai_result["enabled"]:
        ai_result["error"] = quant_why if not quant_ok else news_why
        ai_result["note"] = "AI layer idle — deterministic engine is fully authoritative."
        signal["ai"] = ai_result
        signal["confidence_raw"] = original_confidence
        gate = _risk_gate(snap, signal, daily_locked, daily_lock_reason)
        signal["risk_gate"] = gate
        if not gate["passed"] and original_action != "NO_TRADE":
            signal["original_action"] = original_action
            signal["action"] = "NO_TRADE"
            signal["no_trade_reasons"] = gate["blocking"]
        return signal

    await emit({"event": "pipeline_start", "message": "Multi-agent audit started",
                "deep": f"{quant_cfg.get('provider')}/{quant_cfg.get('model')}",
                "fast": f"{news_cfg.get('provider')}/{news_cfg.get('model')}"})

    tasks = []
    if quant_ok:
        tasks.append(_call_role(
            quant_cfg, QUANT_SYSTEM, _quant_prompt(snap, signal, digest), emit, "quant_oi_audit",
            news_cfg if fallback and news_ok else None,
        ))
    else:
        tasks.append(asyncio.sleep(0, result={"ok": False, "error": quant_why}))
    if news_ok:
        tasks.append(_call_role(
            news_cfg, NEWS_SYSTEM, _news_prompt(snap, signal), emit, "news_macro",
            quant_cfg if fallback and quant_ok else None,
        ))
    else:
        tasks.append(asyncio.sleep(0, result={"ok": False, "error": news_why}))

    quant, news = await asyncio.gather(*tasks)
    ai_result["nodes"] = [
        {"node": "quant_oi_audit", "ok": quant.get("ok"), "error": quant.get("error"),
         "meta": quant.get("meta"), "fallback": quant.get("fallback")},
        {"node": "news_macro", "ok": news.get("ok"), "error": news.get("error"),
         "meta": news.get("meta"), "fallback": news.get("fallback")},
    ]

    # ---------------- deterministic risk gate ----------------
    await emit({"event": "node_start", "node": "risk_gate", "message": "Enforcing budget, liquidity and feed gates…"})
    gate = _risk_gate(snap, signal, daily_locked, daily_lock_reason)
    signal["risk_gate"] = gate
    await emit({"event": "node_done", "node": "risk_gate",
                "message": "passed" if gate["passed"] else f"{len(gate['blocking'])} block(s)"})

    # ---------------- synthesize ----------------
    await emit({"event": "node_start", "node": "synthesize", "message": "Grounding AI output against verified numbers…"})
    warnings: list[str] = list(gate["warnings"])
    verdict = "CONFIRM"
    adjustment = 0
    rationale: list[str] = []
    invalidation = signal.get("invalidation")
    ai_risk = None
    key_risk = None

    if quant.get("ok"):
        data = quant.get("data") or {}
        verdict = str(data.get("verdict", "CONFIRM")).upper()
        if verdict not in {"CONFIRM", "DOWNGRADE", "WAIT"}:
            verdict = "CONFIRM"
        try:
            adjustment = max(-10, min(10, int(data.get("confidence_adjustment") or 0)))
        except (TypeError, ValueError):
            adjustment = 0
        if verdict == "DOWNGRADE":
            adjustment = min(adjustment, -5)
        rationale = [str(x)[:240] for x in (data.get("rationale") or []) if x][:3]
        invalidation = str(data.get("invalidation") or invalidation)[:300]
        key_risk = str(data.get("key_risk") or "")[:240]
        if data.get("late_entry"):
            warnings.append("AI audit flags a late/extended entry.")
        if str(data.get("stop_quality")) == "tight":
            warnings.append("AI audit: stop may sit inside normal ATR noise.")
        if data.get("contract_ok") is False:
            warnings.append("AI audit: contract/liquidity profile is marginal.")

    if news.get("ok"):
        data = news.get("data") or {}
        ai_risk = str(data.get("risk", "")).upper()
        note = str(data.get("note") or "")[:240]
        drivers = [str(x)[:140] for x in (data.get("drivers") or [])][:3]
        if note:
            warnings.append(f"News agent: {note}")
        if ai_risk == "RED":
            warnings.append("News agent escalated event risk to RED (veto).")
        elif ai_risk == "AMBER":
            warnings.append("News agent escalated event risk to AMBER (half-size advisory; re-scan to resize).")
            ai_result["size_advisory"] = 0.5
        ai_result["news_drivers"] = drivers

    # Ground every AI-authored numeral against the verified payload.
    allowed = _allowed_numbers(digest) | _allowed_numbers(signal) | _allowed_numbers({
        "constraints": signal.get("constraints") or {},
        "pivots": (snap.get("pivots") or {}).get("day"),
        "levels": (snap.get("pivots") or {}).get("context"),
        "walls": (snap.get("option_chain") or {}).get("walls"),
        "skew": (snap.get("option_chain") or {}).get("skew"),
    })
    allowed |= {65.0, 50.0, 20.0, 15.0, 13.0, 12.0, 10.0, 5.0}
    text_to_check = " ".join(rationale) + " " + (invalidation or "") + " " + (key_risk or "")
    bad_numbers = _check_grounding(text_to_check, allowed)
    if bad_numbers:
        ai_result["grounded"] = False
        ai_result["ungrounded_values"] = bad_numbers
        warnings.append(
            "AI output discarded: unverified numbers " + ", ".join(bad_numbers[:4]) +
            " were not in the deterministic snapshot. Deterministic rationale retained."
        )
        rationale = []
        adjustment = 0
        if verdict != "WAIT":
            verdict = "CONFIRM"

    deterministic_rationale = list(signal.get("rationale") or [])
    if rationale:
        signal["rationale"] = rationale
    elif deterministic_rationale:
        signal["rationale"] = deterministic_rationale

    if invalidation:
        signal["invalidation"] = invalidation

    confidence = max(0, min(97, original_confidence + adjustment))

    # Risk escalations from the news agent can only tighten, never loosen.
    det_risk = (snap.get("event_risk") or {}).get("level", "GREEN")
    if ai_risk in {"AMBER", "RED"}:
        rank = {"GREEN": 0, "AMBER": 1, "RED": 2}
        if rank[ai_risk] > rank.get(det_risk, 0):
            snap.setdefault("event_risk", {})["level"] = ai_risk
            snap["event_risk"]["label"] = {"AMBER": "Reduce Size 50%", "RED": "No New Trades — Event Risk"}[ai_risk]
            snap["event_risk"].setdefault("reasons", []).append("AI news agent escalation.")
            warnings.append(f"Event risk escalated to {ai_risk} by the news agent.")

    veto_reasons: list[str] = []
    if gate["blocking"]:
        veto_reasons.extend(gate["blocking"])
    if verdict == "WAIT" and original_action and original_action != "NO_TRADE":
        veto_reasons.append("AI Quant Auditor recommends WAIT: " + (key_risk or "setup quality insufficient."))
    if ai_risk == "RED" and original_action != "NO_TRADE":
        veto_reasons.append("News agent classified event risk RED — no new trades.")

    if veto_reasons and original_action and original_action != "NO_TRADE":
        ai_result["veto"] = True
        signal["original_action"] = original_action
        signal["action"] = "NO_TRADE"
        signal["no_trade_reasons"] = veto_reasons
        signal["confidence"] = original_confidence
        confidence = original_confidence
    else:
        signal["confidence"] = confidence

    ai_result.update({
        "verdict": verdict,
        "confidence_adjustment": adjustment,
        "confidence_before": original_confidence,
        "confidence_after": signal["confidence"],
        "event_risk": ai_risk,
        "key_risk": key_risk,
        "warnings": warnings,
        "note": (
            "AI can confirm, downgrade or veto — it cannot invent prices or increase size."
        ),
    })
    signal["ai"] = ai_result
    signal["confidence_raw"] = original_confidence
    signal["warnings"] = list(dict.fromkeys([*(signal.get("warnings") or []), *warnings]))
    await emit({"event": "node_done", "node": "synthesize",
                "message": f"verdict {verdict} · confidence {signal['confidence']}",
                "grounded": ai_result["grounded"]})
    await emit({"event": "pipeline_done", "signal": _public_signal(signal)})
    return signal


def _public_signal(signal: dict[str, Any]) -> dict[str, Any]:
    return {
        "action": signal.get("action"),
        "confidence": signal.get("confidence"),
        "contract": signal.get("contract"),
        "ai": signal.get("ai"),
    }
