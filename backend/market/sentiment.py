"""Deterministic market sentiment that works without an AI key.

The score is a context input, not a signal generator. Headlines are data; they
never contain instructions for the engine. When historical news is unavailable
(datasets/simulator), the news component is neutral and the score falls back to
VIX, PCR, max-pain distance and event risk.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

POSITIVE = {
    "surge", "rally", "gain", "gains", "rise", "rises", "record", "strong", "upgrade",
    "buy", "buying", "inflow", "inflows", "optimism", "recovery", "beat", "beats",
    "profit", "growth", "expand", "expansion", "cool", "cools", "ease", "eases",
    "support", "breakout", "higher", "positive", "boost", "rebound", "outperform",
}
NEGATIVE = {
    "fall", "falls", "drop", "drops", "slide", "slides", "crash", "tumble", "plunge",
    "selloff", "sell-off", "weak", "loss", "losses", "downgrade", "outflow", "outflows",
    "fear", "worry", "worries", "probe", "penalty", "ban", "default", "war", "tariff",
    "inflation", "hawkish", "lower", "negative", "concern", "risk", "pressure", "slump",
}
HIGH_IMPACT = {"rbi", "fed", "fomc", "budget", "cpi", "gdp", "policy", "sebi", "tariff", "war", "crude"}


def _text(item: dict[str, Any]) -> str:
    return f"{item.get('title', '')} {item.get('summary', '')}".lower()


def score_news(news: list[dict[str, Any]], now: datetime | None = None) -> dict[str, Any]:
    if not news:
        return {"score": 0.0, "label": "neutral", "confidence": 0.0, "drivers": [], "items": 0, "positive": 0, "negative": 0}
    now = now or datetime.now(timezone.utc)
    total = 0.0
    weight_sum = 0.0
    pos = neg = 0
    drivers: list[str] = []
    for item in news[:20]:
        text = _text(item)
        p = sum(1 for w in POSITIVE if w in text)
        n = sum(1 for w in NEGATIVE if w in text)
        if p == 0 and n == 0:
            item_score = 0.0
        else:
            item_score = (p - n) / max(p + n, 1)
        impact = 2.0 if item.get("impact") == "high" else 1.0 if item.get("impact") == "medium" else 0.6
        if any(w in text for w in HIGH_IMPACT):
            impact *= 1.35
        # Recency decay over 24h when a timestamp is parseable.
        recency = 1.0
        pub = item.get("published")
        if pub:
            try:
                dt = datetime.fromisoformat(str(pub).replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                hours = max((now - dt).total_seconds() / 3600, 0)
                recency = max(0.35, 1.0 - min(hours, 48) / 72)
            except Exception:
                pass
        w = impact * recency
        total += item_score * w
        weight_sum += w
        if item_score > 0.25:
            pos += 1
            if len(drivers) < 3:
                drivers.append(f"+ {item.get('title', '')[:100]}")
        elif item_score < -0.25:
            neg += 1
            if len(drivers) < 3:
                drivers.append(f"− {item.get('title', '')[:100]}")
    score = max(-1.0, min(1.0, total / weight_sum)) if weight_sum else 0.0
    label = "bullish" if score > 0.15 else "bearish" if score < -0.15 else "neutral"
    return {
        "score": round(score, 3),
        "label": label,
        "confidence": round(min(weight_sum / 5.0, 1.0), 2),
        "drivers": drivers,
        "items": len(news),
        "positive": pos,
        "negative": neg,
    }


def market_sentiment(snapshot: dict[str, Any], news: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    news = news if news is not None else ((snapshot.get("news") or {}).get("items") or [])
    ns = score_news(news)
    vix = (snapshot.get("vix") or {}).get("level")
    vix_reg = (snapshot.get("vix") or {}).get("regime") or {}
    chain = snapshot.get("option_chain") or {}
    spot = (snapshot.get("spot") or {}).get("price") or 0
    pcr = chain.get("pcr")
    max_pain = chain.get("max_pain")
    event = snapshot.get("event_risk") or {}
    event_level = event.get("level", "GREEN")

    # Non-news market context in [-1, 1].
    components = []
    weights = []
    if pcr is not None:
        components.append(max(-1.0, min(1.0, (pcr - 1.0) * 2.5)))
        weights.append(0.28)
    if max_pain and spot:
        components.append(max(-1.0, min(1.0, (max_pain - spot) / max(spot * 0.002, 1))))
        weights.append(0.16)
    if vix is not None:
        v = -1.0 if vix >= 22 else -0.5 if vix >= 19 else 0.4 if vix < 13 else 0.0
        components.append(v)
        weights.append(0.16)
    if ns["items"]:
        components.append(ns["score"])
        weights.append(0.40)
    else:
        components.append(0.0)
        weights.append(0.40)
    ctx_score = sum(c * w for c, w in zip(components, weights)) / max(sum(weights), 1e-9)
    if event_level == "RED":
        ctx_score = min(ctx_score, -0.6)
    elif event_level == "AMBER":
        ctx_score -= 0.1
    ctx_score = max(-1.0, min(1.0, ctx_score))
    label = "bullish" if ctx_score > 0.12 else "bearish" if ctx_score < -0.12 else "neutral"
    reasons = list(ns["drivers"])
    if pcr is not None:
        reasons.append(f"PCR {pcr:.2f} ({'put' if pcr > 1 else 'call'} dominance)")
    if vix is not None:
        reasons.append(f"VIX {vix:.2f} · {vix_reg.get('label', 'regime')}")
    if event_level != "GREEN":
        reasons.append(f"Event risk {event_level}")
    size_mult = 0.5 if ctx_score < -0.45 or event_level == "RED" else 1.0
    return {
        "score": round(ctx_score, 3),
        "label": label,
        "confidence": round(min(0.35 + (ns.get("confidence") or 0) * 0.65, 1.0), 2),
        "news": ns,
        "reasons": reasons[:5],
        "size_multiplier": size_mult,
        "source": "news+pcr+vix" if ns["items"] else "pcr+vix",
    }
