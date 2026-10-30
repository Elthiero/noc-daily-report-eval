"""List models you can use with run_eval.py, so you never have to guess an id.

  python list_models.py openrouter          # text chat models on OpenRouter
  python list_models.py openrouter --free   # only the free ones (ids end in :free)
  python list_models.py adaption            # models your Adaption key can call

Keys are read from .env like run_eval.py. Copy an id exactly as printed
(Adaption ids need the adaption: prefix in run_eval.py).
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


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("provider", choices=["openrouter", "adaption"])
    ap.add_argument("--free", action="store_true", help="OpenRouter: only free models")
    ap.add_argument("--min-context", type=int, default=16000)
    args = ap.parse_args()
    load_env(ROOT / ".env")
    if args.provider == "openrouter":
        openrouter(args.free, args.min_context)
    else:
        adaption()


if __name__ == "__main__":
    main()
