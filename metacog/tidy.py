"""Tidy stage: build one combined long DataFrame across all agents.

Output columns: Agent, AgentID, Cond, Qnum, Correctness, Confidence
Cond is canonicalised to {2C, 4C, OP}. Existing agents (Human, GPT) are read
from their derived_data CSVs; generated agents are reshaped from their graded
xlsx files.
"""

from __future__ import annotations

import glob
import sys
from pathlib import Path

import pandas as pd

from .config import Config, Agent

# Canonicalise any condition spelling to 2C / 4C / OP.
COND_MAP = {"op": "OP", "OP": "OP", "4c": "4C", "4P": "4C", "4C": "4C",
            "2c": "2C", "2P": "2C", "2C": "2C"}
COND_ORDER = ["2C", "4C", "OP"]
STD_COLS = ["Agent", "AgentID", "Cond", "Qnum", "Correctness", "Confidence"]


def _canon_cond(s):
    return s.map(lambda x: COND_MAP.get(str(x), str(x)))


def read_existing(cfg: Config, a: Agent) -> pd.DataFrame | None:
    d = cfg.derived_dir(a)
    fc = d / "correctness_long.csv"
    ff = d / "confidence_long.csv"
    if not (fc.exists() and ff.exists()):
        return None
    corr = pd.read_csv(fc)[["Agent", "AgentID", "Cond", "Qnum", "Correctness"]]
    conf = pd.read_csv(ff)[["Agent", "AgentID", "Cond", "Qnum", "Confidence"]]
    df = corr.merge(conf, on=["Agent", "AgentID", "Cond", "Qnum"], how="outer")
    df["Agent"] = a.key
    df["Cond"] = _canon_cond(df["Cond"])
    return df[STD_COLS]


def read_generated(cfg: Config, a: Agent) -> pd.DataFrame | None:
    files = sorted(glob.glob(str(cfg.raw_dir(a) / "*.xlsx")))
    files = [f for f in files if not Path(f).name.startswith("~$")]
    if not files:
        return None
    parts = []
    for aid, f in enumerate(files, start=1):
        d = pd.read_excel(f)
        need = {"OptionFormat", "Number", "Confidence", "Correctness"}
        if not need.issubset(d.columns):
            raise ValueError(f"{f} missing columns {need - set(d.columns)}")
        d = d.dropna(subset=["OptionFormat"])
        part = pd.DataFrame({
            "Agent": a.key,
            "AgentID": aid,
            "Cond": _canon_cond(d["OptionFormat"]),
            "Qnum": d["Number"].astype(int),
            "Correctness": pd.to_numeric(d["Correctness"], errors="coerce"),
            "Confidence": pd.to_numeric(d["Confidence"], errors="coerce"),
        })
        parts.append(part)
    return pd.concat(parts, ignore_index=True)[STD_COLS]


def load_long(cfg: Config, cache=True) -> pd.DataFrame:
    """Combined long data for every configured agent that has data."""
    parts = []
    for a in cfg.agents:
        df = read_existing(cfg, a) if a.is_existing else read_generated(cfg, a)
        if df is None:
            print(f"[tidy] skipping agent '{a.key}': no data yet", file=sys.stderr)
            continue
        parts.append(df)
    if not parts:
        raise RuntimeError("No agent data found. Generate/grade first, or check paths.")
    long = pd.concat(parts, ignore_index=True)
    long["Cond"] = pd.Categorical(long["Cond"], categories=COND_ORDER, ordered=True)
    if cache:
        out = cfg.results_path("derived")
        out.mkdir(parents=True, exist_ok=True)
        long.to_csv(out / "all_long.csv", index=False)
    return long


def present_keys(cfg: Config, long: pd.DataFrame) -> list[str]:
    """Configured agent keys present in the data, in config order."""
    have = set(long["Agent"].unique())
    return [a.key for a in cfg.agents if a.key in have]
