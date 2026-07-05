#!/usr/bin/env python3
"""Provider-agnostic chat client used by the data-generation and grading scripts.

Supported providers (selected with the ``provider`` argument or the
``AGENT_PROVIDER`` environment variable):

    openai       -> https://api.openai.com/v1/chat/completions      (OPENAI_API_KEY)
    openrouter   -> https://openrouter.ai/api/v1/chat/completions   (OPENROUTER_API_KEY)
    anthropic    -> {ANTHROPIC_BASE_URL}/v1/messages                (ANTHROPIC_API_KEY)
    huggingface  -> https://router.huggingface.co/v1/chat/completions (HF_TOKEN)

The goal is to keep the *experiment itself* identical to the original study:
the caller builds exactly the same prompt string, and this module only changes
which backend the prompt is sent to. The returned value is always the plain
assistant text, so downstream parsing does not need to know the provider.

Requires: requests  (pip install requests)
"""

import os
import sys
import json
from pathlib import Path

try:
    import requests
except Exception:  # pragma: no cover - import guard
    print("Missing dependency: requests. Install with: pip3 install --user requests",
          file=sys.stderr)
    raise


# --------------------------------------------------------------------------
# .env loading (no external dependency)
# --------------------------------------------------------------------------
def load_dotenv(paths=None):
    """Load KEY=VALUE lines from .env files into os.environ (without overwriting).

    Searches, in order: an explicit list of paths, then a ``.env`` in the
    current working directory and in the repository root. Existing environment
    variables always win, so real exported keys are never clobbered.
    """
    if paths is None:
        here = Path(__file__).resolve()
        repo_root = here.parent.parent
        paths = [Path.cwd() / ".env", repo_root / ".env", here.parent / ".env"]
    seen = set()
    for p in paths:
        try:
            p = Path(p)
            if not p.exists() or p in seen:
                continue
            seen.add(p)
            for raw in p.read_text().splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                key = key.strip()
                val = val.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = val
        except Exception as e:  # pragma: no cover - best effort
            print(f"Warning: could not read env file {p}: {e}", file=sys.stderr)


# --------------------------------------------------------------------------
# Provider configuration
# --------------------------------------------------------------------------
def _env_key(*names):
    for n in names:
        v = os.getenv(n)
        if v:
            return v
    return None


def resolve_provider(provider=None):
    provider = (provider or os.getenv("AGENT_PROVIDER") or "openai").strip().lower()
    if provider not in ("openai", "openrouter", "anthropic", "huggingface", "hf"):
        raise ValueError(
            f"Unknown provider '{provider}'. "
            "Use one of: openai, openrouter, anthropic, huggingface."
        )
    if provider == "hf":
        provider = "huggingface"
    return provider


def resolve_model(provider, model=None):
    if model:
        return model
    env_model = os.getenv("AGENT_MODEL")
    if env_model:
        return env_model
    defaults = {
        "openai": "gpt-4",
        "openrouter": "openai/gpt-4",
        "anthropic": "claude-opus-4-8",
        "huggingface": "meta-llama/Meta-Llama-3-8B-Instruct",
    }
    return defaults[provider]


# --------------------------------------------------------------------------
# The single entry point
# --------------------------------------------------------------------------
def chat(prompt, provider=None, model=None, system=None,
         max_tokens=300, temperature=None, timeout=60):
    """Send ``prompt`` to the selected provider and return the assistant text.

    Returns None on any error (and prints details to stderr), matching the
    original ``ask_openai`` contract so callers can keep their error handling.
    """
    provider = resolve_provider(provider)
    model = resolve_model(provider, model)
    if temperature is None:
        env_t = os.getenv("AGENT_TEMPERATURE")
        temperature = float(env_t) if env_t not in (None, "") else None

    try:
        if provider in ("openai", "openrouter", "huggingface"):
            return _chat_openai_compatible(
                provider, model, prompt, system, max_tokens, temperature, timeout
            )
        elif provider == "anthropic":
            return _chat_anthropic(
                model, prompt, system, max_tokens, temperature, timeout
            )
    except Exception as e:
        print(f"Error calling {provider} API:", e, file=sys.stderr)
        return None


def _chat_openai_compatible(provider, model, prompt, system,
                            max_tokens, temperature, timeout):
    if provider == "openai":
        url = (os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
               + "/chat/completions")
        api_key = _env_key("OPENAI_API_KEY")
        key_hint = "OPENAI_API_KEY"
    elif provider == "openrouter":
        url = (os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1").rstrip("/")
               + "/chat/completions")
        api_key = _env_key("OPENROUTER_API_KEY")
        key_hint = "OPENROUTER_API_KEY"
    else:  # huggingface
        url = (os.getenv("HF_BASE_URL", "https://router.huggingface.co/v1").rstrip("/")
               + "/chat/completions")
        api_key = _env_key("HF_TOKEN", "HUGGINGFACEHUB_API_TOKEN", "HUGGING_FACE_HUB_TOKEN")
        key_hint = "HF_TOKEN"

    if not api_key:
        print(f"Missing API key. Set {key_hint} in your environment or .env file.",
              file=sys.stderr)
        return None

    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    payload = {"model": model, "messages": messages, "max_tokens": max_tokens}
    if temperature is not None:
        payload["temperature"] = temperature

    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    r = requests.post(url, headers=headers, json=payload, timeout=timeout)
    r.raise_for_status()
    j = r.json()
    return j["choices"][0]["message"]["content"].strip()


def _chat_anthropic(model, prompt, system, max_tokens, temperature, timeout):
    base = os.getenv("ANTHROPIC_BASE_URL", "https://api.anthropic.com").rstrip("/")
    url = base + "/v1/messages"
    api_key = _env_key("ANTHROPIC_API_KEY")
    if not api_key:
        print("Missing API key. Set ANTHROPIC_API_KEY in your environment or .env file.",
              file=sys.stderr)
        return None

    payload = {
        "model": model,
        "max_tokens": max_tokens,
        "messages": [{"role": "user", "content": prompt}],
    }
    if system:
        payload["system"] = system
    if temperature is not None:
        payload["temperature"] = temperature

    headers = {
        "x-api-key": api_key,
        "anthropic-version": os.getenv("ANTHROPIC_VERSION", "2023-06-01"),
        "Content-Type": "application/json",
    }
    r = requests.post(url, headers=headers, json=payload, timeout=timeout)
    r.raise_for_status()
    j = r.json()
    # Anthropic returns a list of content blocks; concatenate text blocks.
    parts = [b.get("text", "") for b in j.get("content", []) if b.get("type") == "text"]
    return "".join(parts).strip()


if __name__ == "__main__":
    # Tiny smoke test: python3 llm_client.py "hello" [provider] [model]
    load_dotenv()
    p = sys.argv[1] if len(sys.argv) > 1 else "Say hi in one word."
    prov = sys.argv[2] if len(sys.argv) > 2 else None
    mdl = sys.argv[3] if len(sys.argv) > 3 else None
    print(chat(p, provider=prov, model=mdl))
