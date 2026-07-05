#!/usr/bin/env python3
"""LLM-as-judge grading of generated answers.

The original study filled the ``Correctness`` (1/0) column by hand, comparing
each model answer against the predefined ``ModelAnswer`` ground truth. This
script automates that step so the experiment can be reproduced for arbitrary
models: it reads the generated xlsx files, asks a judge LLM whether each answer
is correct given the ground truth, and writes 1/0 into the ``Correctness``
column (openpyxl column 12).

Grading is intentionally lenient about *form* (kanji vs kana, extra words,
punctuation) and strict about *content* (the answer must actually match the
ground truth). For 2P/4P trials the judge is told the answer must correspond to
the correct option.

Model selection for the JUDGE (independent of the answering model):
  export JUDGE_PROVIDER=openai          # openai | openrouter | anthropic | huggingface
  export JUDGE_MODEL=gpt-4o             # a capable model is recommended for grading

Usage:
  python3 grade_correctness.py <dir_or_file> [<dir_or_file> ...]
  python3 grade_correctness.py 1_raw_data/claude_raw
  python3 grade_correctness.py 1_raw_data/claude_raw --out 1_raw_data/claude_graded
  python3 grade_correctness.py 1_raw_data/claude_raw --dry-run

Options:
  --out DIR     Write graded copies to DIR instead of editing files in place.
  --overwrite   Re-grade rows that already have a Correctness value.
  --dry-run     Print judgements without writing files (no API cost if combined
                with JUDGE_SKIP=1, which forces every judgement to 0).

Requires: openpyxl, requests
"""

import os
import sys
import re
import glob
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from llm_client import chat as llm_chat, load_dotenv, resolve_provider, resolve_model

load_dotenv()

try:
    from openpyxl import load_workbook
except Exception:
    print("Missing dependency: openpyxl. Install with: pip3 install --user openpyxl",
          file=sys.stderr)
    sys.exit(2)

# Column layout (1-indexed for openpyxl) — matches the master question file.
COL = {
    "OptionFormat": 1, "Number": 2, "Question": 3,
    "Answer1": 4, "Answer2": 5, "Answer3": 6, "Answer4": 7,
    "ModelAnswer": 8, "ChatGPTAnswerOriginal": 9, "ChatGPTAnswer": 10,
    "Confidence": 11, "Correctness": 12,
}

JUDGE_PROVIDER = resolve_provider(os.getenv("JUDGE_PROVIDER") or os.getenv("AGENT_PROVIDER"))
JUDGE_MODEL = resolve_model(JUDGE_PROVIDER, os.getenv("JUDGE_MODEL") or os.getenv("AGENT_MODEL"))
JUDGE_SKIP = os.getenv("JUDGE_SKIP", "").lower() in ("1", "true", "yes")
RATE_SLEEP = float(os.getenv("JUDGE_SLEEP", "0") or 0)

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
    v = ws.cell(row=r, column=COL[name]).value
    return "" if v is None else str(v).strip()


def build_judge_prompt(ws, r):
    fmt = _cell(ws, r, "OptionFormat")
    question = _cell(ws, r, "Question")
    truth = _cell(ws, r, "ModelAnswer")
    answer = _cell(ws, r, "ChatGPTAnswer") or _cell(ws, r, "ChatGPTAnswerOriginal")
    options = [_cell(ws, r, f"Answer{i}") for i in range(1, 5)]
    options = [o for o in options if o]
    lines = [
        f"Question: {question}",
    ]
    if options:
        lines.append("Options: " + " / ".join(options))
    lines.append(f"Ground-truth correct answer: {truth}")
    lines.append(f"Respondent's answer: {answer}")
    lines.append("Is the respondent's answer correct? Reply 1 or 0.")
    return "\n".join(lines), fmt, truth, answer


def parse_verdict(text):
    """Extract a 1/0 verdict from the judge's reply. Returns int or None."""
    if text is None:
        return None
    m = re.search(r"[01]", text)
    return int(m.group(0)) if m else None


def grade_file(path, out_path=None, overwrite=False, dry_run=False):
    wb = load_workbook(path)
    ws = wb.worksheets[0]
    n = ws.max_row
    graded = skipped = 0
    for r in range(2, n + 1):
        # Skip empty rows (no question).
        if not _cell(ws, r, "Question"):
            continue
        existing = ws.cell(row=r, column=COL["Correctness"]).value
        if existing not in (None, "") and not overwrite:
            skipped += 1
            continue
        prompt, fmt, truth, answer = build_judge_prompt(ws, r)
        if JUDGE_SKIP:
            verdict = 0
        else:
            reply = llm_chat(prompt, provider=JUDGE_PROVIDER, model=JUDGE_MODEL,
                             system=JUDGE_SYSTEM, max_tokens=5, temperature=0)
            verdict = parse_verdict(reply)
            if RATE_SLEEP:
                time.sleep(RATE_SLEEP)
        if verdict is None:
            print(f"  [warn] {Path(path).name} row {r}: no verdict parsed "
                  f"(answer={answer!r} truth={truth!r}); left blank", file=sys.stderr)
            continue
        graded += 1
        if dry_run:
            print(f"  {Path(path).name} row {r} [{fmt}] "
                  f"answer={answer!r} truth={truth!r} -> {verdict}")
        else:
            ws.cell(row=r, column=COL["Correctness"], value=verdict)
    if not dry_run:
        dest = Path(out_path) if out_path else Path(path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        wb.save(dest)
        print(f"{Path(path).name}: graded {graded}, skipped {skipped} -> {dest}")
    else:
        print(f"{Path(path).name}: would grade {graded}, skipped {skipped} (dry-run)")
    return graded, skipped


def collect_files(targets):
    files = []
    for t in targets:
        p = Path(t)
        if p.is_dir():
            files.extend(sorted(glob.glob(str(p / "*.xlsx"))))
        elif p.is_file():
            files.append(str(p))
        else:
            print(f"Warning: not found: {t}", file=sys.stderr)
    # Skip Excel lock/temp files.
    return [f for f in files if not Path(f).name.startswith("~$")]


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    flags = [a for a in argv if a.startswith("--")]
    overwrite = "--overwrite" in flags
    dry_run = "--dry-run" in flags
    out_dir = None
    if "--out" in argv:
        i = argv.index("--out")
        out_dir = argv[i + 1] if i + 1 < len(argv) else None
        args = [a for a in args if a != out_dir]

    if not args:
        print(__doc__)
        return 1

    files = collect_files(args)
    if not files:
        print("No .xlsx files found.", file=sys.stderr)
        return 1

    print(f"[grade] judge provider={JUDGE_PROVIDER} model={JUDGE_MODEL} "
          f"files={len(files)} skip={JUDGE_SKIP} dry_run={dry_run}", file=sys.stderr)
    total_g = total_s = 0
    for f in files:
        out_path = None
        if out_dir:
            out_path = str(Path(out_dir) / Path(f).name)
        g, s = grade_file(f, out_path=out_path, overwrite=overwrite, dry_run=dry_run)
        total_g += g
        total_s += s
    print(f"Done. graded={total_g} skipped={total_s}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
