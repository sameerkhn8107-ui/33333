"""Provider-based AI model gateway.

Emergent Universal Key models (OpenAI / Anthropic / Gemini) are the shared infrastructure for every agent.
Users can add their own Groq, OpenRouter, OpenAI, Anthropic or Gemini keys (stored in the vault) and pick
them as primary or fallback. Every call is metered in `usage_events`. Token counts come from the provider
when it reports them; otherwise they are estimated (chars/4) and flagged `estimated: true`.
"""
import asyncio
import json
import os
import time

import httpx

import vault
from engine import LLM_LOCK, now, uid

db = None

EMERGENT = [
    {"id": "emergent:anthropic:claude-sonnet-5-5", "label": "Claude Sonnet 5.5", "caps": ["stream", "web_search", "tools", "long_context"], "price": (3.0, 15.0)},
    {"id": "emergent:anthropic:claude-haiku-5-5", "label": "Claude Haiku 5.5", "caps": ["stream", "web_search", "fast"], "price": (1.0, 5.0)},
    {"id": "emergent:openai:gpt-5.2", "label": "GPT-5.2", "caps": ["stream", "tools"], "price": (1.25, 10.0)},
    {"id": "emergent:openai:gpt-5-mini", "label": "GPT-5 mini", "caps": ["stream", "fast"], "price": (0.25, 2.0)},
    {"id": "emergent:gemini:gemini-3.5-flash", "label": "Gemini 3.5 Flash", "caps": ["stream", "web_search", "vision", "fast"], "price": (0.3, 2.5)},
    {"id": "emergent:gemini:gemini-2.5-pro", "label": "Gemini 2.5 Pro", "caps": ["stream", "web_search", "vision", "long_context"], "price": (1.25, 10.0)},
]
OWN = {
    "groq": {"name": "Groq", "base": "https://api.groq.com/openai/v1", "models": ["llama-3.3-70b-versatile", "openai/gpt-oss-120b", "llama-3.1-8b-instant"]},
    "openrouter": {"name": "OpenRouter", "base": "https://openrouter.ai/api/v1", "models": ["openrouter/auto", "meta-llama/llama-3.3-70b-instruct", "deepseek/deepseek-chat"]},
    "openai": {"name": "OpenAI (own key)", "base": "https://api.openai.com/v1", "models": ["gpt-5.2", "gpt-5-mini"]},
    "anthropic": {"name": "Anthropic (own key)", "base": "https://api.anthropic.com/v1", "models": ["claude-sonnet-4-5", "claude-haiku-4-5"]},
    "gemini": {"name": "Google Gemini (own key)", "base": "https://generativelanguage.googleapis.com/v1beta/openai", "models": ["gemini-2.5-flash", "gemini-2.5-pro"]},
}
SARVAM = [
    {"id": "sarvam:sarvam:sarvam-105b", "label": "Sarvam 105B", "caps": ["stream", "tools", "indic_languages"], "price": None},
    {"id": "sarvam:sarvam:gemma4", "label": "Sarvam · Gemma 4 (vision)", "caps": ["stream", "vision"], "price": None},
]
SARVAM_TEXT, SARVAM_VISION = SARVAM[0]["id"], SARVAM[1]["id"]
SARVAM_BASE = "https://api.sarvam.ai/v2"
SARVAM_ATTEMPTS = 5  # total attempts per AI response (transient failures only)
DEFAULT = EMERGENT[0]["id"]


def sarvam_on() -> bool:
    return bool(os.environ.get("SARVAM_API_KEY"))


class PermanentError(Exception):
    pass


async def _sarvam_stream(mid, system, history, prompt, usage, images=None):
    model = mid.split(":", 2)[2]
    content = prompt if not images else [{"type": "text", "text": prompt}, *({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b}"}} for b in images)]
    body = {"model": model, "messages": [{"role": "system", "content": system}, *history, {"role": "user", "content": content}], "stream": True, "max_tokens": 8192}
    if model.startswith("sarvam-105b"):
        body["reasoning_effort"] = "none"  # fastest responses; hidden reasoning otherwise consumes the output budget
    headers = {"api-subscription-key": os.environ["SARVAM_API_KEY"], "Content-Type": "application/json"}
    async with _client().stream("POST", SARVAM_BASE + "/chat/completions", headers=headers, json=body) as r:
        if r.status_code >= 400:
            txt = (await r.aread()).decode("utf-8", "ignore")[:300]
            if r.status_code in (400, 401, 402, 403, 404, 422):
                raise PermanentError({402: "Sarvam AI credits exhausted", 403: "Sarvam AI key is invalid or lacks access", 401: "Sarvam AI key is invalid"}.get(r.status_code, f"sarvam {r.status_code}: {txt}"))
            raise RuntimeError(f"sarvam {r.status_code}: {txt}")
        async for line in r.aiter_lines():
            if not line.startswith("data: ") or line.strip() == "data: [DONE]":
                continue
            try:
                j = json.loads(line[6:])
            except ValueError:
                continue
            if j.get("usage"):
                usage.update(pt=j["usage"].get("prompt_tokens", 0), ct=j["usage"].get("completion_tokens", 0))
            for ch in j.get("choices") or []:
                d = (ch.get("delta") or {}).get("content")
                if d:
                    yield d


_HTTP = None


def _client() -> httpx.AsyncClient:
    """One pooled HTTP client (keep-alive) for all provider calls: avoids a TLS handshake per request."""
    global _HTTP
    if _HTTP is None:
        _HTTP = httpx.AsyncClient(timeout=httpx.Timeout(120, connect=10), limits=httpx.Limits(max_connections=50, max_keepalive_connections=20))
    return _HTTP
SECOND = "emergent:gemini:gemini-3.5-flash"


class BudgetError(Exception):
    pass


def model_catalog(creds: dict) -> list:
    out = [{**m, "via": "sarvam", "available": sarvam_on(), "price_note": "billed by Sarvam AI"} for m in SARVAM]
    out += [{**m, "via": "emergent", "available": bool(os.environ.get("EMERGENT_LLM_KEY")), "price_note": "estimated list price per 1M tokens"} for m in EMERGENT]
    for p, spec in OWN.items():
        ok = creds.get(p, {}).get("status") == "connected"
        for m in spec["models"]:
            out.append({"id": f"own:{p}:{m}", "label": f"{m} · {spec['name']}", "caps": ["stream"], "price": None, "via": p,
                        "available": ok, "needs": None if ok else f"Add and test your {spec['name']} key in Integrations"})
    return out


def _price(mid):
    m = next((x for x in EMERGENT if x["id"] == mid), None)
    return m["price"] if m else None


async def _record(ws_id, mid, agent_id, pt, ct, est, ok, err, t0):
    pr = _price(mid)
    cost = round((pt * pr[0] + ct * pr[1]) / 1e6, 6) if pr else None
    await db.usage_events.insert_one({"id": uid(), "workspace_id": ws_id, "model_id": mid, "provider": mid.split(":")[1], "via": mid.split(":")[0],
                                      "agent_id": agent_id, "prompt_tokens": pt, "completion_tokens": ct, "estimated": est, "cost_usd_est": cost,
                                      "latency_ms": int((time.time() - t0) * 1000), "ok": ok, "error": (err or "")[:300] or None, "created_at": now()})
    await db.workspaces.update_one({"id": ws_id}, {"$inc": {"usage.llm_calls": 1}})


async def _emergent_stream(mid, system, history, prompt, web, images=None):
    from emergentintegrations.llm.chat import ImageContent, LlmChat, StreamDone, TextDelta, UserMessage
    _, prov, model = mid.split(":", 2)
    chat = LlmChat(api_key=os.environ["EMERGENT_LLM_KEY"], session_id=uid(), system_message=system,
                   initial_messages=[{"role": "system", "content": system}, *history]).with_model(prov, model)
    if web and prov == "anthropic":
        chat = chat.with_tools([{"type": "web_search_20250305", "name": "web_search", "max_uses": 4}])
    elif web and prov == "gemini":
        chat = chat.with_tools([{"googleSearch": {}}])
    msg = UserMessage(text=prompt, file_contents=[ImageContent(image_base64=b) for b in images]) if images else UserMessage(text=prompt)
    async for ev in chat.stream_message(msg):
        if isinstance(ev, TextDelta):
            yield ev.content
        elif isinstance(ev, StreamDone):
            break


async def _own_stream(ws_id, mid, system, history, prompt, usage):
    _, prov, model = mid.split(":", 2)
    creds = await vault.get(ws_id, prov)
    if not creds:
        raise RuntimeError(f"No {prov} key saved")
    msgs = [{"role": "system", "content": system}, *history, {"role": "user", "content": prompt}]
    headers = {"Authorization": f"Bearer {creds['api_key']}", "Content-Type": "application/json"}
    body = {"model": model, "messages": msgs, "stream": True}
    if prov in ("openai", "groq", "openrouter"):
        body["stream_options"] = {"include_usage": True}
    if True:
        async with _client().stream("POST", OWN[prov]["base"] + "/chat/completions", headers=headers, json=body) as r:
            if r.status_code >= 400:
                txt = (await r.aread()).decode("utf-8", "ignore")[:300]
                raise RuntimeError(f"{prov} {r.status_code}: {txt}")
            async for line in r.aiter_lines():
                if not line.startswith("data: ") or line.strip() == "data: [DONE]":
                    continue
                try:
                    j = json.loads(line[6:])
                except ValueError:
                    continue
                if j.get("usage"):
                    usage.update(pt=j["usage"].get("prompt_tokens", 0), ct=j["usage"].get("completion_tokens", 0))
                for ch in j.get("choices") or []:
                    d = (ch.get("delta") or {}).get("content")
                    if d:
                        yield d


async def chain_for(ws, images=None) -> list:
    if sarvam_on():  # Sarvam AI powers every AI response
        return [SARVAM_VISION if images else SARVAM_TEXT]
    ai = (ws.get("settings") or {}).get("ai") or {}
    chain = [ai.get("primary") or DEFAULT, *(ai.get("fallbacks") or [])]
    if ai.get("fallback_enabled", True):
        chain += [DEFAULT, SECOND]
    seen, out = set(), []
    for m in chain:
        if m and m not in seen:
            seen.add(m)
            out.append(m)
    return out


async def stream(ws, system, prompt, history=None, web=False, agent_id=None, model=None, images=None):
    """Async generator of text deltas with fallback. Yields ('delta', str) then ('meta', {...})."""
    history = history or []
    chain = [model] if model else await chain_for(ws, images)
    if sarvam_on() and not (model or "").startswith("own:"):
        chain = [SARVAM_VISION if images else SARVAM_TEXT]
    errors = []
    for mid in chain:
        tries = SARVAM_ATTEMPTS if mid.startswith("sarvam:") else 2
        for attempt in range(tries):
            t0, usage, out = time.time(), {}, []
            try:
                if mid.startswith("sarvam:"):
                    async for d in _sarvam_stream(mid, system, history, prompt, usage, images):
                        out.append(d)
                        yield ("delta", d)
                    if not out:
                        raise RuntimeError("Sarvam returned an empty response")
                elif mid.startswith("emergent:"):
                    async with LLM_LOCK:
                        async for d in _emergent_stream(mid, system, history, prompt, web, images):
                            out.append(d)
                            yield ("delta", d)
                elif images:
                    raise RuntimeError("This model is text-only; images need a vision model")
                else:
                    async for d in _own_stream(ws["id"], mid, system, history, prompt, usage):
                        out.append(d)
                        yield ("delta", d)
                text = "".join(out)
                est = "pt" not in usage
                pt = usage.get("pt") or (len(system) + len(prompt) + sum(len(h["content"]) for h in history)) // 4
                ct = usage.get("ct") or len(text) // 4
                await _record(ws["id"], mid, agent_id, pt, ct, est, True, None, t0)
                yield ("meta", {"model": mid, "fallback_used": mid != chain[0], "errors": errors})
                return
            except Exception as e:  # noqa: BLE001
                msg = str(e)
                await _record(ws["id"], mid, agent_id, 0, 0, True, False, msg, t0)
                if "budget" in msg.lower() or "402" in msg:
                    raise BudgetError("AI balance exhausted. The app owner needs to top up the AI balance.")
                if out:  # partial stream already delivered; do not duplicate with another model
                    raise
                if isinstance(e, PermanentError):
                    errors.append(msg)
                    break
                if mid.startswith("sarvam:") and attempt < tries - 1:  # transient: exponential backoff, max 5 attempts
                    await asyncio.sleep(min(8, 0.5 * 2 ** attempt))
                    continue
                if ("429" in msg or "rate" in msg.lower()) and attempt == 0:
                    await asyncio.sleep(3)
                    continue
                errors.append(f"{mid}: {msg[:160]}")
                break
    if sarvam_on():
        raise RuntimeError("TEAMLO AI could not get a response after 5 attempts. " + " | ".join(errors)[:300])
    raise RuntimeError("All configured models failed. " + " | ".join(errors)[:600])


async def complete(ws, system, prompt, history=None, web=False, agent_id=None, model=None) -> str:
    out = []
    async for kind, val in stream(ws, system, prompt, history, web, agent_id, model):
        if kind == "delta":
            out.append(val)
    return "".join(out)
