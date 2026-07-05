"""Provider-agnostic chat client.

Providers: openai, openrouter, anthropic, huggingface, and openai_compatible
(any OpenAI Chat-Completions-compatible endpoint, e.g. PLaMo — you supply the
base_url and the name of the env var holding the key).

The returned value is always the assistant's plain text, so callers never need
to know which backend produced it.
"""

from __future__ import annotations

import os
import sys

import requests

_OPENAI_LIKE = {"openai", "openrouter", "huggingface", "openai_compatible"}

_DEFAULT_BASE = {
    "openai": "https://api.openai.com/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "huggingface": "https://router.huggingface.co/v1",
}


def chat(prompt, provider, model, *, base_url=None, api_key_env=None,
         system=None, max_tokens=300, temperature=None, timeout=60):
    """Send one user prompt and return the assistant text (or None on error)."""
    provider = (provider or "openai").lower()
    try:
        if provider in _OPENAI_LIKE:
            return _openai_like(provider, model, prompt, base_url, api_key_env,
                                system, max_tokens, temperature, timeout)
        if provider == "anthropic":
            return _anthropic(model, prompt, api_key_env, system,
                              max_tokens, temperature, timeout)
        raise ValueError(f"unknown provider {provider!r}")
    except Exception as e:  # noqa: BLE001 - surface, keep contract
        print(f"[llm] error calling {provider}/{model}: {e}", file=sys.stderr)
        return None


def _key(api_key_env, default_env):
    env = api_key_env or default_env
    val = os.getenv(env)
    if not val:
        print(f"[llm] missing API key: set {env} in the environment or .env",
              file=sys.stderr)
    return val


def _openai_like(provider, model, prompt, base_url, api_key_env,
                 system, max_tokens, temperature, timeout):
    default_env = {
        "openai": "OPENAI_API_KEY",
        "openrouter": "OPENROUTER_API_KEY",
        "huggingface": "HF_TOKEN",
        "openai_compatible": "OPENAI_API_KEY",
    }[provider]
    base = (base_url
            or os.getenv(f"{provider.upper()}_BASE_URL")
            or _DEFAULT_BASE.get(provider))
    if not base:
        raise ValueError(f"provider {provider!r} needs a base_url")
    url = base.rstrip("/") + "/chat/completions"

    key_env = api_key_env
    if not key_env and provider == "huggingface":
        # accept common HF token env names
        for cand in ("HF_TOKEN", "HUGGINGFACEHUB_API_TOKEN", "HUGGING_FACE_HUB_TOKEN"):
            if os.getenv(cand):
                key_env = cand
                break
    api_key = _key(key_env, default_env)
    if not api_key:
        return None

    messages = ([{"role": "system", "content": system}] if system else []) + \
               [{"role": "user", "content": prompt}]
    payload = {"model": model, "messages": messages, "max_tokens": max_tokens}
    if temperature is not None:
        payload["temperature"] = temperature

    r = requests.post(url, headers={"Authorization": f"Bearer {api_key}",
                                    "Content-Type": "application/json"},
                      json=payload, timeout=timeout)
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"].strip()


def _anthropic(model, prompt, api_key_env, system, max_tokens, temperature, timeout):
    base = os.getenv("ANTHROPIC_BASE_URL", "https://api.anthropic.com").rstrip("/")
    api_key = _key(api_key_env, "ANTHROPIC_API_KEY")
    if not api_key:
        return None
    payload = {"model": model, "max_tokens": max_tokens,
               "messages": [{"role": "user", "content": prompt}]}
    if system:
        payload["system"] = system
    if temperature is not None:
        payload["temperature"] = temperature
    headers = {"x-api-key": api_key,
               "anthropic-version": os.getenv("ANTHROPIC_VERSION", "2023-06-01"),
               "Content-Type": "application/json"}
    r = requests.post(base + "/v1/messages", headers=headers, json=payload, timeout=timeout)
    r.raise_for_status()
    j = r.json()
    return "".join(b.get("text", "") for b in j.get("content", [])
                   if b.get("type") == "text").strip()
