"""Model clients.

The prefix of a model name selects the provider and the API key it uses:

  prefix          provider (API, not the chat app)     key environment variable
  adaption:       Adaption Labs (Responses API, SDK)   ADAPTION_API_KEY
  openai:         OpenAI                               OPENAI_API_KEY
  anthropic:      Anthropic (OpenAI-compatible API)    ANTHROPIC_API_KEY
  gemini:         Google Gemini (OpenAI-compatible)    GEMINI_API_KEY
  deepseek:       DeepSeek                             DEEPSEEK_API_KEY
  kimi:           Moonshot AI / Kimi                   MOONSHOT_API_KEY
  (no prefix)     OpenRouter, or any endpoint set in   EVAL_API_KEY
                  EVAL_BASE_URL                        (+ EVAL_BASE_URL)
  oracle          no API call; answers with the reference solution (free smoke test)

Examples: adaption:qwen3.5-397b, openai:gpt-5-mini, gemini:gemini-2.5-flash,
deepseek:deepseek-chat, openai/gpt-5-mini (OpenRouter). Use the exact model id
from the provider's model list. Each provider's base URL can be overridden with
<PREFIX>_BASE_URL (for example GEMINI_BASE_URL) if it changes.
"""
import os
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
    if prefix == "adaption":
        return "adaption"
    if prefix in PROVIDERS:
        return prefix
    return "openrouter"


def required_key(model):
    """Name of the environment variable the model needs, or None."""
    p = provider_of(model)
    if p == "oracle":
        return None
    if p == "adaption":
        return "ADAPTION_API_KEY"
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
        self._adaption = None

    def chat(self, model, system, user, temperature=None, max_tokens=16000, retries=4):
        p = provider_of(model)
        if p == "adaption":
            return self._chat_adaption(model.split(":", 1)[1], system, user, temperature, max_tokens, retries)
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
        for attempt in range(retries):
            try:
                t0 = time.time()
                r = requests.post(f"{base_url}/chat/completions", json=body,
                                  headers=headers, timeout=self.timeout)
                latency = time.time() - t0
                if r.status_code == 429 or r.status_code >= 500:
                    last_err = f"HTTP {r.status_code}: {r.text[:300]}"
                    time.sleep(10 * (attempt + 1))
                    continue
                if r.status_code >= 400:
                    raise RuntimeError(f"HTTP {r.status_code}: {r.text[:500]}")
                data = r.json()
                if "choices" not in data:
                    last_err = f"no choices in response: {str(data)[:300]}"
                    time.sleep(10 * (attempt + 1))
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
                time.sleep(10 * (attempt + 1))
        raise RuntimeError(f"API call failed after {retries} attempts: {last_err}")

    # ---------------------------------------------------------------- Adaption
    def _chat_adaption(self, model, system, user, temperature, max_tokens, retries):
        if self._adaption is None:
            from adaption import Adaption  # pip install adaption
            self._adaption = Adaption(timeout=self.timeout)
        kwargs = {"model": model, "instructions": system,
                  "input": user if isinstance(user, str) else as_messages(user),
                  "max_output_tokens": max_tokens}
        if temperature is not None:
            kwargs["temperature"] = temperature
        stream = os.environ.get("ADAPTION_STREAM", "1") != "0"
        last_err = None
        for attempt in range(retries):
            try:
                t0 = time.time()
                if stream:
                    # Long answers are streamed piece by piece: the server does
                    # not have to hold the whole reply before sending it.
                    text, final, status = [], None, None
                    for ev in self._adaption.responses.create(stream=True, **kwargs):
                        etype = getattr(ev, "type", "") or ""
                        if etype == "response.output_text.delta" and ev.delta:
                            text.append(ev.delta)
                        elif etype in ("response.completed", "response.incomplete", "response.failed"):
                            final, status = ev.response, etype.split(".", 1)[1]
                        elif etype == "error" or etype.endswith(".error"):
                            raise RuntimeError(f"stream error event: {ev.model_dump() if hasattr(ev, 'model_dump') else ev}")
                    if status == "failed":
                        raise RuntimeError(f"response failed: {getattr(final, 'error', None)}")
                    content = (getattr(final, "output_text", None) if final is not None else None) or "".join(text)
                    resp = final
                else:
                    resp = self._adaption.responses.create(**kwargs)
                    content, status = resp.output_text or "", getattr(resp, "status", None)
                latency = time.time() - t0
                usage = getattr(resp, "usage", None) if resp is not None else None
                usage = usage.model_dump() if hasattr(usage, "model_dump") else (usage or {})
                return {
                    "content": content or "",
                    "reasoning": None,
                    "finish_reason": status,
                    "model_reported": getattr(resp, "model", model) if resp is not None else model,
                    "usage": usage,
                    "cost_usd": 0.0,  # Adaption bills in credits, not USD
                    "latency_s": round(latency, 2),
                    "streamed": stream,
                }
            except Exception as e:  # noqa: BLE001
                detail = [f"{type(e).__name__}: {e}"]
                for attr in ("status_code", "body"):
                    if getattr(e, attr, None):
                        detail.append(f"{attr}={str(getattr(e, attr))[:300]}")
                last_err = " | ".join(detail)
                time.sleep(10 * (attempt + 1))
        raise RuntimeError(f"Adaption call failed after {retries} attempts: {last_err}")
