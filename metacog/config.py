"""Configuration model loaded from models.yaml."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml


# --- .env loading (no external dependency) ---------------------------
def load_dotenv(paths=None):
    """Load KEY=VALUE lines from .env into os.environ without overwriting."""
    if paths is None:
        paths = [Path.cwd() / ".env", REPO_ROOT / ".env"]
    for p in paths:
        try:
            p = Path(p)
            if not p.exists():
                continue
            for raw in p.read_text().splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k, v = k.strip(), v.strip().strip('"').strip("'")
                if k and k not in os.environ:
                    os.environ[k] = v
        except Exception:
            pass


REPO_ROOT = Path(__file__).resolve().parent.parent

# Default env var holding the API key for each provider.
DEFAULT_KEY_ENV = {
    "openai": "OPENAI_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "huggingface": "HF_TOKEN",
    "openai_compatible": "OPENAI_API_KEY",
}


@dataclass
class Agent:
    key: str                      # internal id (column "Agent" in long data)
    label: str                    # figure / table label
    color: str = "#333333"
    shape: str = "o"              # matplotlib/plotnine marker
    source: str = "generate"      # "existing" (data in repo) or "generate"
    derived_dir: str | None = None  # subfolder under 1_raw_data/derived_data (existing agents)
    provider: str | None = None
    model: str | None = None
    base_url: str | None = None
    api_key_env: str | None = None
    raw_dir: str | None = None    # where generated xlsx live
    file_prefix: str | None = None

    @property
    def is_existing(self) -> bool:
        return self.source == "existing"

    def key_env(self) -> str:
        if self.api_key_env:
            return self.api_key_env
        return DEFAULT_KEY_ENV.get(self.provider or "", "OPENAI_API_KEY")


@dataclass
class Judge:
    provider: str = "openai"
    model: str = "gpt-4o"
    api_key_env: str | None = None

    def key_env(self) -> str:
        return self.api_key_env or DEFAULT_KEY_ENV.get(self.provider, "OPENAI_API_KEY")


@dataclass
class Config:
    questions: str
    n_agents: int
    raw_root: str
    results_dir: str
    judge: Judge
    agents: list[Agent]
    max_tokens: int = 300
    temperature: float | None = None
    sleep_seconds: float = 1.0
    path: Path = field(default=REPO_ROOT / "models.yaml")

    # --- convenience --------------------------------------------------
    def agent(self, key: str) -> Agent:
        for a in self.agents:
            if a.key == key:
                return a
        raise KeyError(f"no agent with key {key!r}")

    @property
    def keys(self) -> list[str]:
        return [a.key for a in self.agents]

    def color_map(self) -> dict[str, str]:
        return {a.label: a.color for a in self.agents}

    def shape_map(self) -> dict[str, str]:
        return {a.label: a.shape for a in self.agents}

    def label_of(self, key: str) -> str:
        return self.agent(key).label

    def raw_dir(self, a: Agent) -> Path:
        return Path(a.raw_dir) if a.raw_dir else Path(self.raw_root) / f"{a.key}_raw"

    def derived_dir(self, a: Agent) -> Path:
        # Existing agents keep their canonical folder; generated agents get one
        # under the Python results tree so R and Python outputs never clash.
        if a.is_existing and a.derived_dir:
            return Path(self.raw_root) / "derived_data" / a.derived_dir
        return Path(self.results_dir) / "derived" / a.key

    def results_path(self, *parts) -> Path:
        return Path(self.results_dir).joinpath(*parts)


def load_config(path: str | os.PathLike = None) -> Config:
    path = Path(path) if path else (REPO_ROOT / "models.yaml")
    with open(path) as f:
        raw = yaml.safe_load(f)

    j = raw.get("judge", {}) or {}
    judge = Judge(provider=j.get("provider", "openai"),
                  model=j.get("model", "gpt-4o"),
                  api_key_env=j.get("api_key_env"))

    gen = raw.get("generation", {}) or {}
    agents = [Agent(**a) for a in raw["agents"]]

    cfg = Config(
        questions=raw["questions"],
        n_agents=int(raw.get("n_agents", 87)),
        raw_root=raw.get("raw_root", "1_raw_data"),
        results_dir=raw.get("results_dir", "results"),
        judge=judge,
        agents=agents,
        max_tokens=int(gen.get("max_tokens", 300)),
        temperature=gen.get("temperature", None),
        sleep_seconds=float(gen.get("sleep_seconds", 1.0)),
        path=Path(path),
    )
    load_dotenv()
    return cfg
