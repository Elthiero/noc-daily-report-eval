"""List models you can use with run_eval.py, so you never have to guess an id.

  python list_models.py openrouter          # text chat models on OpenRouter
  python list_models.py openrouter --free   # only the free ones (ids end in :free)
  python list_models.py adaption            # models your Adaption key can call
  python list_models.py openai              # models your OpenAI key can call
  python list_models.py anthropic           # models your Anthropic key can call
  python list_models.py gemini              # models your Gemini key can call

Keys are read from .env like run_eval.py. Copy an id exactly as printed
(the list prints the prefix run_eval.py needs, e.g. openai:<id>).
"""
import argparse
import os
import sys

import requests

from evalkit.envfile import load_env
from run_eval import ROOT


def openrouter(free_only, min_context):
    r = requests.get("https://openrouter.ai/api/v1/models", timeout=60)
    r.raise_for_status()
    rows = []
    for m in r.json().get("data", []):
        arch = m.get("architecture") or {}
        outputs = arch.get("output_modalities") or ["text"]
        inputs = arch.get("input_modalities") or ["text"]
        if "text" not in outputs or "text" not in inputs:
            continue                                  # voice, image or video models
        price = m.get("pricing") or {}
        try:
            p_in = float(price.get("prompt") or 0) * 1e6
            p_out = float(price.get("completion") or 0) * 1e6
        except ValueError:
            continue
        free = m["id"].endswith(":free") or (p_in == 0 and p_out == 0)
        if free_only and not free:
            continue
        ctx = m.get("context_length") or 0
        if ctx < min_context:
            continue
        rows.append((m["id"], ctx, p_in, p_out))
    rows.sort(key=lambda x: (x[2] + x[3], x[0]))
    print(f"{'model id (use as --models)':60s} {'context':>9s} {'$/M in':>8s} {'$/M out':>8s}")
    for mid, ctx, p_in, p_out in rows:
        print(f"{mid:60s} {ctx:>9,d} {p_in:>8.2f} {p_out:>8.2f}")
    print(f"\n{len(rows)} models. Prompts are about 3,400 tokens, so any context of 16,000+ works."
          "\nFree models are often rate limited or busy: if one returns HTTP 429/503, try another.")


def adaption():
    if not os.environ.get("ADAPTION_API_KEY"):
        sys.exit("ADAPTION_API_KEY is not set (put it in .env)")
    from adaption import Adaption
    client = Adaption()
    models = client.models.list(type="hosted")
    items = getattr(models, "data", None) or list(models)
    print("Use these as --models adaption:<id>")
    for m in items:
        mid = getattr(m, "id", None) or (m.get("id") if isinstance(m, dict) else m)
        print(f"  adaption:{mid}")


def direct(provider):
    key_env = {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY", "gemini": "GEMINI_API_KEY"}[provider]
    key = os.environ.get(key_env)
    if not key:
        sys.exit(f"{key_env} is not set (put it in .env)")
    if provider == "openai":
        r = requests.get("https://api.openai.com/v1/models",
                         headers={"Authorization": f"Bearer {key}"}, timeout=60)
    elif provider == "anthropic":
        r = requests.get("https://api.anthropic.com/v1/models?limit=100",
                         headers={"x-api-key": key, "anthropic-version": "2023-06-01"}, timeout=60)
    else:
        r = requests.get("https://generativelanguage.googleapis.com/v1beta/openai/models",
                         headers={"Authorization": f"Bearer {key}"}, timeout=60)
    if r.status_code >= 400:
        sys.exit(f"HTTP {r.status_code}: {r.text[:300]}")
    ids = sorted(m.get("id", "") for m in r.json().get("data", []))
    skip = ("embedding", "tts", "whisper", "dall-e", "image", "audio", "realtime", "moderation",
            "transcribe", "search", "imagen", "veo", "aqa", "embed")
    ids = [i.replace("models/", "") for i in ids if i and not any(w in i.lower() for w in skip)]
    print(f"Use these as --models {provider}:<id>")
    for i in ids:
        print(f"  {provider}:{i}")
    print("\nPrefer the newest general chat models. Check the provider's price page before a big run.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("provider", choices=["openrouter", "adaption", "openai", "anthropic", "gemini"])
    ap.add_argument("--free", action="store_true", help="OpenRouter: only free models")
    ap.add_argument("--min-context", type=int, default=16000)
    args = ap.parse_args()
    load_env(ROOT / ".env")
    if args.provider == "openrouter":
        openrouter(args.free, args.min_context)
    elif args.provider == "adaption":
        adaption()
    else:
        direct(args.provider)


if __name__ == "__main__":
    main()
