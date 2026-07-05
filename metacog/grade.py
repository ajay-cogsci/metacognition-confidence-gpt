"""Grading stage: LLM-as-judge fills the Correctness column.

Each generated answer is compared against the predefined ModelAnswer ground
truth. Grading is lenient about form (kanji/kana, extra words) and strict about
content; multiple-choice answers must match the correct option.
"""

from __future__ import annotations

import re
import sys
import glob
import time
from pathlib import Path

from openpyxl import load_workbook

from . import llm
from .config import Config, Agent
from .generate import COL

JUDGE_SYSTEM = (
    "You are a strict but fair grader for a Japanese general-knowledge quiz. "
    "You are given the question, the ground-truth correct answer, and a "
    "respondent's answer. Decide whether the respondent's answer is correct. "
    "Ignore differences in formatting, kanji vs kana, added explanations, or "
    "extra confidence text; judge only whether the substantive answer matches "
    "the ground truth. For multiple-choice items the answer must correspond to "
    "the correct option. Reply with exactly one character: 1 if correct, 0 if "
    "incorrect. Do not output anything else."
)


def _cell(ws, r, name):
    v = ws.cell(r, COL[name]).value
    return "" if v is None else str(v).strip()


def build_prompt(ws, r):
    opts = [_cell(ws, r, f"Answer{i}") for i in range(1, 5)]
    opts = [o for o in opts if o]
    lines = [f"Question: {_cell(ws, r, 'Question')}"]
    if opts:
        lines.append("Options: " + " / ".join(opts))
    lines.append(f"Ground-truth correct answer: {_cell(ws, r, 'ModelAnswer')}")
    ans = _cell(ws, r, "Answer") or _cell(ws, r, "AnswerRaw")
    lines.append(f"Respondent's answer: {ans}")
    lines.append("Is the respondent's answer correct? Reply 1 or 0.")
    return "\n".join(lines)


def parse_verdict(text):
    if text is None:
        return None
    m = re.search(r"[01]", text)
    return int(m.group(0)) if m else None


def grade_file(cfg: Config, path, overwrite=False, skip_api=False):
    wb = load_workbook(path)
    ws = wb.worksheets[0]
    graded = skipped = 0
    for r in range(2, ws.max_row + 1):
        if not _cell(ws, r, "Question"):
            continue
        if ws.cell(r, COL["Correctness"]).value not in (None, "") and not overwrite:
            skipped += 1
            continue
        if skip_api:
            verdict = 0
        else:
            reply = llm.chat(build_prompt(ws, r), cfg.judge.provider, cfg.judge.model,
                             api_key_env=cfg.judge.key_env(), system=JUDGE_SYSTEM,
                             max_tokens=5, temperature=0)
            verdict = parse_verdict(reply)
            if cfg.sleep_seconds:
                time.sleep(cfg.sleep_seconds)
        if verdict is None:
            print(f"  [warn] {Path(path).name} row {r}: no verdict", file=sys.stderr)
            continue
        ws.cell(r, COL["Correctness"], verdict)
        graded += 1
    wb.save(path)
    return graded, skipped


def grade(cfg: Config, only_keys=None, overwrite=False, skip_api=False):
    todo = [a for a in cfg.agents if not a.is_existing
            and (only_keys is None or a.key in only_keys)]
    for a in todo:
        files = sorted(glob.glob(str(cfg.raw_dir(a) / "*.xlsx")))
        files = [f for f in files if not Path(f).name.startswith("~$")]
        if not files:
            print(f"[grade] {a.key}: no files in {cfg.raw_dir(a)}", file=sys.stderr)
            continue
        print(f"[grade] {a.key}: {len(files)} files with judge "
              f"{cfg.judge.provider}/{cfg.judge.model}", file=sys.stderr)
        tg = ts = 0
        for f in files:
            g, s = grade_file(cfg, f, overwrite=overwrite, skip_api=skip_api)
            tg += g
            ts += s
        print(f"[grade] {a.key}: graded {tg}, skipped {ts}")
