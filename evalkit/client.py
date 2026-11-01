"""Model clients.

The prefix of a model name selects the provider and the API key it uses:

  prefix          provider (API, not the chat app)     key environment variable
  openai:         OpenAI                               OPENAI_API_KEY
  anthropic:      Anthropic (OpenAI-compatible API)    ANTHROPIC_API_KEY
  gemini:         Google Gemini (OpenAI-compatible)    GEMINI_API_KEY
  deepseek:       DeepSeek                             DEEPSEEK_API_KEY
  kimi:           Moonshot AI / Kimi                   MOONSHOT_API_KEY
  (no prefix)     OpenRouter, or any endpoint set in   EVAL_API_KEY
                  EVAL_BASE_URL                        (+ EVAL_BASE_URL)
  oracle          no API call; answers with the reference solution (free smoke test)

Examples: openai:gpt-5-mini, gemini:gemini-2.5-flash,
deepseek:deepseek-chat, openai/gpt-5-mini (OpenRouter). Use the exact model id
from the provider's model list. Each provider's base URL can be overridden with
<PREFIX>_BASE_URL (for example GEMINI_BASE_URL) if it changes.
"""
import os
import re
import time

import requests

DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"

# prefix -> (default base URL, API key env var)
PROVIDERS = {
    "openai": ("https://api.openai.com/v1", "OPENAI_API_KEY"),
    "anthropic": ("https://api.anthropic.com/v1", "ANTHROPIC_API_KEY"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "GEMINI_API_KEY"),
    "deepseek": ("https://api.deepseek.com/v1", "DEEPSEEK_API_KEY"),
    "kimi": ("https://api.moonshot.ai/v1", "MOONSHOT_API_KEY"),
}


def provider_of(model):
    if model == "oracle":
        return "oracle"
    prefix = model.split(":", 1)[0] if ":" in model else None
    if prefix in PROVIDERS:
        return prefix
    return "openrouter"


def required_key(model):
    """Name of the environment variable the model needs, or None."""
    p = provider_of(model)
    if p == "oracle":
        return None
    if p in PROVIDERS:
        return PROVIDERS[p][1]
    return "EVAL_API_KEY"


def as_messages(user):
    """`user` is either one prompt string or a list of {role, content} turns."""
    if isinstance(user, str):
        return [{"role": "user", "content": user}]
    return [{"role": m["role"], "content": m["content"]} for m in user]


class ChatClient:
    def __init__(self, timeout=300):
        self.timeout = timeout

    def chat(self, model, system, user, temperature=None, max_tokens=16000, retries=4):
        p = provider_of(model)
        if p in PROVIDERS:
            default_url, key_env = PROVIDERS[p]
            base_url = os.environ.get(f"{p.upper()}_BASE_URL", default_url)
            return self._chat_openai(model.split(":", 1)[1], system, user, temperature, max_tokens,
                                     retries, base_url, os.environ.get(key_env, ""), provider=p)
        base_url = os.environ.get("EVAL_BASE_URL") or DEFAULT_BASE_URL
        return self._chat_openai(model, system, user, temperature, max_tokens, retries,
                                 base_url, os.environ.get("EVAL_API_KEY", ""), provider="openrouter")

    # ---------------------------------------------------------------- OpenAI-compatible
    def _chat_openai(self, model, system, user, temperature, max_tokens, retries,
                     base_url, api_key, provider):
        base_url = base_url.rstrip("/")
        body = {
            "model": model,
            "messages": [{"role": "system", "content": system}] + as_messages(user),
        }
        # OpenAI's newer models only accept max_completion_tokens
        body["max_completion_tokens" if provider == "openai" else "max_tokens"] = max_tokens
        if temperature is not None:
            body["temperature"] = temperature
        if "openrouter.ai" in base_url:
            body["usage"] = {"include": True}  # OpenRouter returns the cost in USD
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        last_err = None
        attempt, rate_waits = 0, 0
        while attempt < retries:
            try:
                t0 = time.time()
                r = requests.post(f"{base_url}/chat/completions", json=body,
                                  headers=headers, timeout=self.timeout)
                latency = time.time() - t0
                if r.status_code == 429:
                    info = rate_limit_info(r)
                    if info["billing"]:
                        # out of credit or over a spending cap (Gemini project spend cap,
                        # OpenAI insufficient_quota): waiting cannot help
                        raise RuntimeError(f"spending limit reached: {info['summary']}")
                    if info["daily"]:
                        # daily quota (OpenRouter free models: 50 requests/day; Gemini API
                        # "PerDay" quotas): retrying now cannot help. Fail fast so the run
                        # stops and --resume continues after the reset.
                        raise RuntimeError(f"daily request limit reached: {info['summary']}")
                    if rate_waits < 8:
                        # per-minute limit: wait as long as the provider asks, then retry
                        # without using up one of the normal retries
                        rate_waits += 1
                        last_err = f"HTTP 429: {info['summary']}"
                        time.sleep(min(max(info["wait_s"] or 20, 5) + 2, 120))
                        continue
                    raise RuntimeError(f"rate limit still hit after {rate_waits} waits: {info['summary']}")
                if r.status_code >= 500:
                    last_err = f"HTTP {r.status_code}: {r.text[:300]}"
                    attempt += 1
                    time.sleep(10 * attempt)
                    continue
                if r.status_code >= 400:
                    raise RuntimeError(f"HTTP {r.status_code}: {r.text[:500]}")
                data = r.json()
                if "choices" not in data:
                    last_err = f"no choices in response: {str(data)[:300]}"
                    attempt += 1
                    time.sleep(10 * attempt)
                    continue
                msg = data["choices"][0]["message"]
                usage = data.get("usage") or {}
                return {
                    "content": msg.get("content") or "",
                    "reasoning": msg.get("reasoning") or msg.get("reasoning_content"),
                    "finish_reason": data["choices"][0].get("finish_reason"),
                    "model_reported": data.get("model"),
                    "usage": usage,
                    "cost_usd": float(usage.get("cost") or 0),
                    "latency_s": round(latency, 2),
                }
            except requests.RequestException as e:
                last_err = str(e)
                attempt += 1
                time.sleep(10 * attempt)
        raise RuntimeError(f"API call failed after {retries} attempts: {last_err}")


def rate_limit_info(r):
    """Read a 429 answer: is it a daily quota, how long to wait, and which limit.
    Google puts the limit name and the wait after the first few hundred characters
    and writes 'PerDay' as one word, so look at the whole body."""
    text = r.text or ""
    low = text.lower()
    daily = any(w in low for w in ("per-day", "per day", "perday", "requests_per_day", "daily"))
    billing = any(w in low for w in ("spending cap", "spend cap", "insufficient_quota", "credit balance",
                                     "out of credits", "payment required"))
    m = re.search(r'"message"\s*:\s*"([^"]+)"', text)
    message = m.group(1).strip() if m else ""
    wait = None
    m = re.search(r'"retryDelay"\s*:\s*"([\d.]+)s"', text) or re.search(r"retry in ([\d.]+)\s*s", low)
    if m:
        wait = float(m.group(1))
    elif r.headers.get("Retry-After", "").replace(".", "", 1).isdigit():
        wait = float(r.headers["Retry-After"])
    limits = re.findall(r"Quota exceeded for metric: ([^\n\\\"]+)", text)
    limits += re.findall(r'"quotaId"\s*:\s*"([^"]+)"', text)
    if limits:
        summary = "limit: " + "; ".join(dict.fromkeys(s.strip() for s in limits))
    elif message:
        summary = " ".join(message.split())[:300]
    else:
        summary = " ".join(text.split())[:300]
    if wait:
        summary += f" (provider asks to wait {wait:.0f}s)"
    return {"daily": daily, "billing": billing, "wait_s": wait, "summary": summary}
