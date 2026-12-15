"""Check pilot prerequisites without revealing secrets.

Run with the keys loaded:  uv run --extra run --env-file .env python scripts/pilot_preflight.py MODEL...
Prints only whether each key is set and whether each model ID is served by its provider.
"""

from __future__ import annotations

import os
import sys

KEYS = {"claude": "ANTHROPIC_API_KEY", "gpt": "OPENAI_API_KEY", "gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY")}
JUDGES = ("claude-sonnet-4-6", "gpt-5.5")  # lab_core.evaluation.run_eval.JUDGE_MODELS


def _provider(model: str) -> str:
    return next((p for p in KEYS if model.startswith(p)), "?")


def _has_key(provider: str) -> bool:
    names = KEYS.get(provider, ())
    names = (names,) if isinstance(names, str) else names
    return any(os.environ.get(n) for n in names)


def _served(provider: str) -> set[str]:
    if provider == "claude":
        import anthropic
        return {m.id for m in anthropic.Anthropic().models.list(limit=1000)}
    if provider == "gpt":
        import openai
        return {m.id for m in openai.OpenAI().models.list()}
    if provider == "gemini":
        from google import genai
        client = genai.Client()  # keep a reference: the pager needs the client open
        return {m.name.removeprefix("models/") for m in client.models.list()}
    return set()


def main(models: list[str]) -> int:
    from lab_core.evaluation.run_eval import JUDGE_MODELS
    ok = True
    if tuple(JUDGE_MODELS) != JUDGES:
        print(f"note: lab-core judges are {JUDGE_MODELS}")
    wanted = list(dict.fromkeys([*models, *JUDGE_MODELS]))
    for p in sorted({_provider(m) for m in wanted}):
        print(f"key for {p}: {'set' if _has_key(p) else 'MISSING'}")
        ok &= _has_key(p)
    cache: dict[str, set[str]] = {}
    for m in wanted:
        p = _provider(m)
        if not _has_key(p):
            continue
        try:
            cache.setdefault(p, _served(p))
        except Exception as exc:  # noqa: BLE001 — report the class only, never a payload
            print(f"{m}: could not list models ({type(exc).__name__})")
            ok = False
            continue
        hit = m in cache[p]
        near = sorted(x for x in cache[p] if x.startswith(m.split("-")[0] + "-" + m.split("-")[1]))[:8] if not hit else []
        print(f"{m}: {'served' if hit else 'NOT SERVED'}{'  (similar: ' + ', '.join(near) + ')' if near else ''}")
        ok &= hit
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
