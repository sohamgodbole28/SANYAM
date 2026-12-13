"""Universal AI provider layer.

One async interface for OpenAI, Google Gemini, Anthropic, and any
OpenAI-compatible gateway (OpenCode Go, OpenRouter, Groq, Together, DeepSeek,
Ollama, vLLM). The UI can assign separate models to fast scanner/news work and
deep reasoning/debate work, and can test connectivity + latency before saving.
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
import uuid
from typing import Any

import httpx
from tenacity import AsyncRetrying, retry_if_exception, stop_after_attempt, wait_exponential

log = logging.getLogger(__name__)

# OpenCode Go routing needs a stable session id and a real client user agent.
# It is intentionally process-wide: one NiftySignal instance is one client.
OPENCODE_SESSION_ID = os.getenv("OPENCODE_SESSION_ID") or uuid.uuid4().hex
CLIENT_USER_AGENT = os.getenv("NIFTYSIGNAL_USER_AGENT") or "NiftySignal/1.0"


def _extra_headers(base: str) -> dict[str, str]:
    """Headers required by gateways that route agent traffic.

    OpenCode Go rejects requests without x-opencode-session even when the API
    key is valid. The same stable id is used for prompt-cache/routing affinity.
    """
    headers = {"User-Agent": CLIENT_USER_AGENT}
    if "opencode.ai" in (base or ""):
        headers["x-opencode-session"] = OPENCODE_SESSION_ID
    return headers


PROVIDER_INFO: dict[str, dict[str, Any]] = {
    "openai": {
        "name": "OpenAI / ChatGPT",
        "base_url": "https://api.openai.com/v1",
        "key_env": "OPENAI_API_KEY",
        "key_hint": "sk-...",
        "models": ["gpt-4o", "gpt-4o-mini", "gpt-4.1", "gpt-4.1-mini", "o3-mini", "o4-mini"],
        "docs": "https://platform.openai.com/api-keys",
        "kind": "openai",
    },
    "google": {
        "name": "Google Gemini",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "key_env": "GEMINI_API_KEY",
        "key_hint": "AIza...",
        "models": ["gemini-2.5-pro", "gemini-2.5-flash", "gemini-2.0-flash", "gemini-2.5-flash-lite"],
        "docs": "https://aistudio.google.com/app/apikey",
        "kind": "google",
    },
    "anthropic": {
        "name": "Anthropic Claude",
        "base_url": "https://api.anthropic.com/v1",
        "key_env": "ANTHROPIC_API_KEY",
        "key_hint": "sk-ant-...",
        "models": ["claude-sonnet-4-20250514", "claude-opus-4-20250514", "claude-3-5-haiku-20241022"],
        "docs": "https://console.anthropic.com/",
        "kind": "anthropic",
    },
    "openai_compatible": {
        "name": "OpenCode Go / OpenAI-Compatible Gateway",
        "base_url": "https://opencode.ai/inference/go/openai/v1",
        "key_env": "OPENAI_COMPATIBLE_API_KEY",
        "env_keys": ["OPENAI_COMPATIBLE_API_KEY", "OPENCODE_API_KEY"],
        "key_hint": "OpenCode Go / gateway key",
        "models": ["deepseek-v4.1-flash", "openrouter/auto", "custom-model-id"],
        "model_labels": {"deepseek-v4.1-flash": "DeepSeek V4.1 Flash 1017"},
        "docs": "OpenCode Go base URL is prefilled; any OpenAI-compatible gateway works if the URL ends in /v1.",
        "kind": "openai",
    },
    "openrouter": {
        "name": "OpenRouter",
        "base_url": "https://openrouter.ai/api/v1",
        "key_env": "OPENROUTER_API_KEY",
        "key_hint": "sk-or-...",
        "models": ["openai/gpt-4o", "anthropic/claude-sonnet-4", "google/gemini-2.5-pro", "deepseek/deepseek-chat"],
        "docs": "https://openrouter.ai/keys",
        "kind": "openai",
    },
    "groq": {
        "name": "Groq",
        "base_url": "https://api.groq.com/openai/v1",
        "key_env": "GROQ_API_KEY",
        "key_hint": "gsk_...",
        "models": ["llama-3.3-70b-versatile", "llama-3.1-8b-instant", "deepseek-r1-distill-llama-70b"],
        "docs": "https://console.groq.com/keys",
        "kind": "openai",
    },
    "deepseek": {
        "name": "DeepSeek",
        "base_url": "https://api.deepseek.com/v1",
        "key_env": "DEEPSEEK_API_KEY",
        "key_hint": "sk-...",
        "models": ["deepseek-chat", "deepseek-reasoner"],
        "docs": "https://platform.deepseek.com/",
        "kind": "openai",
    },
    "ollama": {
        "name": "Ollama (local)",
        "base_url": "http://localhost:11434/v1",
        "key_env": "",
        "key_hint": "no key needed",
        "models": ["qwen3", "llama3.2", "deepseek-r1:8b"],
        "docs": "Run `ollama serve` and pull a model.",
        "kind": "openai",
    },
    "mock": {
        "name": "Mock (offline deterministic test)",
        "base_url": "mock://local",
        "key_env": "",
        "key_hint": "no key needed",
        "models": ["mock-auditor"],
        "docs": "Offline provider for testing the AI wiring. It reads the verified payload and returns deterministic JSON. Never use it for live decisions.",
        "kind": "mock",
    },
}


class ProviderError(RuntimeError):
    def __init__(self, message: str, status: int | None = None, detail: str = ""):
        super().__init__(message)
        self.status = status
        self.detail = detail


def resolve(cfg: dict[str, Any]) -> dict[str, Any]:
    provider = (cfg.get("provider") or "openai").lower()
    info = PROVIDER_INFO.get(provider, PROVIDER_INFO["openai_compatible"])
    key = cfg.get("api_key") or ""
    if not key:
        for env_name in info.get("env_keys") or [info.get("key_env", "")]:
            if env_name and os.getenv(env_name):
                key = os.getenv(env_name, "")
                break
    base = (cfg.get("base_url") or info.get("base_url") or "").rstrip("/")
    if provider == "openai_compatible" and not base:
        raise ProviderError(
            "OpenAI-compatible provider needs a Base URL (e.g. https://your-gateway/v1).",
            detail="Set Base URL in Settings → AI Provider.",
        )
    if not key and provider not in {"ollama", "mock"}:
        raise ProviderError(
            f"No API key configured for {info['name']}.",
            detail=f"Paste a key in Settings or set {info.get('key_env') or 'the gateway key'} in the environment.",
        )
    model = cfg.get("model") or (info.get("models") or ["gpt-4o"])[0]
    max_tokens = int(cfg.get("max_tokens", 700))
    # Reasoning models spend completion tokens on hidden reasoning before they
    # emit the JSON answer. A 900-token cap returns finish_reason=length with an
    # empty content field, which looks like a provider failure.
    if any(tag in str(model).lower() for tag in ("deepseek-v4.1-flash", "deepseek-reasoner", "deepseek-r1", "reasoner")):
        max_tokens = max(max_tokens, 6000)
    return {
        "provider": provider, "kind": info["kind"], "base": base, "key": key,
        "model": model,
        "temperature": float(cfg.get("temperature", 0.2)),
        "max_tokens": max_tokens,
        "name": info["name"],
    }


def _retryable(exc: BaseException) -> bool:
    if isinstance(exc, ProviderError):
        return exc.status in {429, 500, 502, 503, 504} if exc.status else False
    return isinstance(exc, (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError))


async def _post(url: str, headers: dict[str, str], body: dict[str, Any], timeout: float) -> httpx.Response:
    async with httpx.AsyncClient(timeout=timeout) as client:
        return await client.post(url, headers=headers, json=body)


def _error_from_response(resp: httpx.Response, provider: str) -> ProviderError:
    status = resp.status_code
    detail = ""
    try:
        data = resp.json()
        detail = json.dumps(data)[:600]
        if isinstance(data, dict):
            err = data.get("error")
            if isinstance(err, dict):
                detail = str(err.get("message") or err.get("status") or detail)[:400]
            elif isinstance(err, str):
                detail = err[:400]
            elif data.get("message"):
                detail = str(data["message"])[:400]
    except Exception:
        detail = (resp.text or "")[:400]
    friendly = {
        401: "Invalid API key / authentication failed.",
        403: "Access forbidden (key permissions or region).",
        404: "Endpoint/model not found — check the model ID and Base URL.",
        429: "Rate limited by the provider — retry or switch to the fallback model.",
        400: "Provider rejected the request — check model ID and parameters.",
    }.get(status, f"{provider} returned HTTP {status}.")
    return ProviderError(friendly, status=status, detail=detail)


def _payload_from_prompt(user: str) -> dict[str, Any]:
    if not user:
        return {}
    start = user.find("{")
    end = user.rfind("}")
    if start < 0 or end <= start:
        return {}
    try:
        data = json.loads(user[start:end + 1])
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _mock_completion(system: str, user: str, model: str, started: float) -> dict[str, Any]:
    """Deterministic offline auditor used to test the pipeline without keys.

    It never invents market data: every number in its rationale comes from the
    prompt payload. The behaviour is intentionally simple and explainable.
    """
    if "Reply with exactly" in system:
        text = "OK"
    else:
        payload = _payload_from_prompt(user)
        signal = payload.get("signal") or {}
        verified = payload.get("verified_market") or {}
        action = signal.get("action") or verified.get("signal_action") or "NO_TRADE"
        confidence = signal.get("confidence") or verified.get("signal_score") or 0
        spot = verified.get("spot")
        pcr = verified.get("pcr")
        conf = verified.get("confluence") or {}
        sent = payload.get("sentiment") or payload.get("deterministic_sentiment") or {}
        sent_score = float(sent.get("score") or 0)
        direction = "bearish" if str(action).endswith("PE") else "bullish"
        aligned = sent_score if direction == "bullish" else -sent_score
        tier = conf.get("tier")
        htf = verified.get("htf_ema_15m")
        warnings = " ".join(str(w).lower() for w in (signal.get("warnings") or []))

        if "Macro & News Sentiment" in system:
            det = ((payload.get("deterministic_event_risk") or {}).get("level") or "GREEN")
            rank = {"GREEN": 0, "AMBER": 1, "RED": 2}
            risk = det
            if aligned <= -0.70:
                risk = "RED"
            elif aligned <= -0.35 and rank.get(det, 0) < 1:
                risk = "AMBER"
            headlines = payload.get("headlines") or []
            drivers = [str(h.get("title"))[:110] for h in headlines[:2] if h.get("title")]
            if not drivers:
                drivers = [f"Deterministic sentiment score {sent_score:+.2f}."]
            data = {
                "risk": risk,
                "note": (
                    f"Sentiment {sent.get('label', 'neutral')} at {sent_score:+.2f}; "
                    f"deterministic event risk {det}."
                ),
                "drivers": drivers,
                "confidence_adjustment": 0,
            }
        else:
            verdict = "CONFIRM"
            adjustment = 0
            key_risk = "No material contradiction found in the verified payload."
            if str(action) == "NO_TRADE":
                verdict = "WAIT"
                key_risk = "The deterministic engine already returned NO_TRADE."
            elif tier == "D" or (htf in {"bullish", "bearish"} and htf != direction):
                verdict = "DOWNGRADE"
                adjustment = -5
                key_risk = (
                    f"Confluence tier {tier or 'n/a'} and 15m EMA {htf or 'n/a'} "
                    f"do not support {direction}."
                )
            elif aligned <= -0.45:
                verdict = "WAIT"
                key_risk = f"Sentiment {sent_score:+.2f} is strongly opposed to {direction}."
            elif "late" in warnings or "chasing" in warnings:
                verdict = "DOWNGRADE"
                adjustment = -3
                key_risk = "The engine already warns about a late/extended entry."
            rationale = [
                f"Spot {spot} with engine confidence {confidence}/100.",
                f"PCR {pcr if pcr is not None else 'n/a'} and confluence "
                f"{conf.get('score', 'n/a')}/100 (tier {tier or 'n/a'}).",
                f"Sentiment {sent_score:+.2f} versus a {direction} setup.",
            ]
            trigger = (signal.get("trigger") or {})
            invalidation = signal.get("invalidation") or (
                f"Invalidate if price closes back through the {trigger.get('name', 'trigger')} level."
            )
            data = {
                "verdict": verdict,
                "confidence_adjustment": adjustment,
                "rationale": rationale,
                "invalidation": invalidation,
                "key_risk": key_risk,
                "late_entry": "late" in warnings,
                "stop_quality": "ok",
                "contract_ok": True,
            }
        text = json.dumps(data, separators=(",", ":"))
    latency = round((time.perf_counter() - started) * 1000, 1)
    return {
        "text": text,
        "provider": "mock", "provider_name": PROVIDER_INFO["mock"]["name"],
        "model": model, "base_url": "mock://local",
        "latency_ms": latency, "usage": {"mock": True},
    }


async def chat_completion(
    cfg: dict[str, Any],
    system: str,
    user: str,
    json_mode: bool = True,
    timeout: float = 45.0,
) -> dict[str, Any]:
    r = resolve(cfg)
    provider, kind = r["provider"], r["kind"]
    model = r["model"]
    started = time.perf_counter()
    last_exc: BaseException | None = None

    if kind == "mock":
        return _mock_completion(system, user, model, started)

    async for attempt in AsyncRetrying(
        stop=stop_after_attempt(2),
        wait=wait_exponential(multiplier=1.2, min=1, max=3),
        retry=retry_if_exception(_retryable),
        reraise=False,
    ):
        with attempt:
            try:
                if kind == "anthropic":
                    url = f"{r['base']}/messages"
                    headers = {
                        "x-api-key": r["key"], "anthropic-version": "2023-06-01",
                        "content-type": "application/json", **_extra_headers(r["base"]),
                    }
                    body = {
                        "model": model, "max_tokens": r["max_tokens"],
                        "temperature": r["temperature"], "system": system,
                        "messages": [{"role": "user", "content": user}],
                    }
                    resp = await _post(url, headers, body, timeout)
                    if resp.status_code >= 400:
                        raise _error_from_response(resp, provider)
                    data = resp.json()
                    text = "".join(
                        block.get("text", "") for block in data.get("content", [])
                        if isinstance(block, dict) and block.get("type") == "text"
                    )
                    usage = data.get("usage", {})
                elif kind == "google":
                    url = f"{r['base']}/models/{model}:generateContent"
                    headers = {"x-goog-api-key": r["key"], "content-type": "application/json", **_extra_headers(r["base"])}
                    body: dict[str, Any] = {
                        "systemInstruction": {"parts": [{"text": system}]},
                        "contents": [{"role": "user", "parts": [{"text": user}]}],
                        "generationConfig": {
                            "temperature": r["temperature"],
                            "maxOutputTokens": r["max_tokens"],
                        },
                    }
                    if json_mode:
                        body["generationConfig"]["responseMimeType"] = "application/json"
                    resp = await _post(url, headers, body, timeout)
                    if resp.status_code >= 400:
                        raise _error_from_response(resp, provider)
                    data = resp.json()
                    candidates = data.get("candidates") or []
                    parts = (((candidates[0] if candidates else {}).get("content") or {}).get("parts")) or []
                    text = "".join(p.get("text", "") for p in parts if isinstance(p, dict))
                    usage = data.get("usageMetadata", {})
                else:  # openai / openai-compatible
                    url = f"{r['base']}/chat/completions"
                    headers = {"Authorization": f"Bearer {r['key']}", "content-type": "application/json", **_extra_headers(r["base"])}
                    if provider == "openrouter":
                        headers["HTTP-Referer"] = "http://localhost:3000"
                        headers["X-Title"] = "NiftySignal"
                    body = {
                        "model": model,
                        "messages": [
                            {"role": "system", "content": system},
                            {"role": "user", "content": user},
                        ],
                        "temperature": r["temperature"],
                        "max_tokens": r["max_tokens"],
                    }
                    if json_mode:
                        body["response_format"] = {"type": "json_object"}
                    resp = await _post(url, headers, body, timeout)
                    if resp.status_code >= 400:
                        raise _error_from_response(resp, provider)
                    data = resp.json()
                    choice = (data.get("choices") or [{}])[0]
                    text = (choice.get("message") or {}).get("content") or ""
                    usage = data.get("usage", {})
                latency = round((time.perf_counter() - started) * 1000, 1)
                return {
                    "text": text if isinstance(text, str) else str(text),
                    "provider": provider, "provider_name": r["name"],
                    "model": model, "base_url": r["base"],
                    "latency_ms": latency, "usage": usage,
                }
            except BaseException as exc:
                last_exc = exc
                if not _retryable(exc):
                    raise
    raise last_exc or ProviderError("AI provider call failed.")


def extract_json(text: str) -> dict[str, Any] | None:
    if not text:
        return None
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        data = json.loads(cleaned)
        return data if isinstance(data, dict) else None
    except Exception:
        pass
    match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if match:
        try:
            data = json.loads(match.group(0))
            return data if isinstance(data, dict) else None
        except Exception:
            return None
    return None


async def list_models(cfg: dict[str, Any], timeout: float = 20.0) -> dict[str, Any]:
    """Fetch the provider's model list where the API supports it.

    Static presets remain the fallback. OpenCode Go exposes its catalog at
    /inference/go/v1/models even though chat lives under /openai/v1.
    """
    cfg2 = dict(cfg)
    if "opencode.ai" in (cfg2.get("base_url") or "") and not cfg2.get("api_key"):
        # The Go catalog is public; chat still requires a real key.
        cfg2["api_key"] = "public"
    r = resolve(cfg2)
    provider, kind, base, key = r["provider"], r["kind"], r["base"], r["key"]
    headers: dict[str, str] = {**_extra_headers(base)}
    if kind == "mock":
        return {"models": PROVIDER_INFO["mock"]["models"], "source": "static"}
    if provider == "anthropic":
        url = f"{base}/models"
        headers.update({"x-api-key": key, "anthropic-version": "2023-06-01"})
    elif kind == "google":
        url = f"{base}/models?key={key}"
    else:
        if "opencode.ai" in base and base.rstrip("/").endswith("/openai/v1"):
            # The Go catalog endpoint is public; a bad key can make it 401.
            url = base.rstrip("/")[: -len("/openai/v1")] + "/v1/models"
        else:
            url = f"{base}/models"
            headers["Authorization"] = f"Bearer {key}"
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.get(url, headers=headers)
        if resp.status_code >= 400:
            raise _error_from_response(resp, provider)
        data = resp.json()
        rows = data.get("data") if isinstance(data, dict) else None
        if rows is None and isinstance(data, dict):
            rows = data.get("models")
        items: list[dict[str, Any]] = []
        seen: set[str] = set()
        for row in rows or []:
            if not isinstance(row, dict):
                continue
            model_id = row.get("id") or row.get("name") or ""
            model_id = str(model_id)
            if model_id.startswith("models/"):
                model_id = model_id.split("/", 1)[1]
            if not model_id or model_id in seen:
                continue
            seen.add(model_id)
            name = str(row.get("name") or model_id)
            items.append({
                "id": model_id,
                "name": name,
                "canonical_id": row.get("canonical_id"),
            })
        items.sort(key=lambda x: x["id"])
        return {
            "models": [x["id"] for x in items],
            "items": items,
            "source": url,
            "provider": provider,
        }
    except ProviderError:
        raise
    except Exception as exc:
        raise ProviderError(f"Could not fetch models: {type(exc).__name__}", detail=str(exc)[:300]) from exc


async def test_connection(cfg: dict[str, Any]) -> dict[str, Any]:
    started = time.perf_counter()
    try:
        result = await chat_completion(
            {**cfg, "max_tokens": 24, "temperature": 0},
            system="Reply with exactly: OK",
            user="Connection test. Reply with exactly OK.",
            json_mode=False,
            timeout=20.0,
        )
        return {
            "ok": True,
            "http_status": 200,
            "latency_ms": result["latency_ms"],
            "provider": result["provider"],
            "provider_name": result["provider_name"],
            "model": result["model"],
            "sample": (result["text"] or "").strip()[:80],
            "base_url": result["base_url"],
            "diagnostic": "Connection succeeded.",
        }
    except ProviderError as exc:
        return {
            "ok": False, "http_status": exc.status,
            "latency_ms": round((time.perf_counter() - started) * 1000, 1),
            "provider": cfg.get("provider"), "model": cfg.get("model"),
            "error": str(exc), "diagnostic": exc.detail or str(exc),
        }
    except Exception as exc:
        return {
            "ok": False, "http_status": None,
            "latency_ms": round((time.perf_counter() - started) * 1000, 1),
            "provider": cfg.get("provider"), "model": cfg.get("model"),
            "error": f"{type(exc).__name__}: {exc}",
            "diagnostic": "Network/timeout error. Check the Base URL, VPN/firewall, and that the gateway is reachable.",
        }
