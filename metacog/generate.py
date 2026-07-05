"""Generation stage: call each model's API, one xlsx per agent.

The prompt construction and answer/confidence parsing are ported verbatim from
the original study so results are comparable; only the backend model changes.
"""

from __future__ import annotations

import re
import sys
import time
from pathlib import Path

from openpyxl import load_workbook

from . import llm
from .config import Config, Agent

# Column layout (1-indexed) of the master question / response file.
COL = {
    "OptionFormat": 1, "Number": 2, "Question": 3,
    "Answer1": 4, "Answer2": 5, "Answer3": 6, "Answer4": 7,
    "ModelAnswer": 8, "AnswerRaw": 9, "Answer": 10,
    "Confidence": 11, "Correctness": 12,
}


def load_questions(path):
    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb.worksheets[0]
    rows = []
    for row in ws.iter_rows(values_only=True):
        rows.append(["" if v is None else str(v) for v in row])
    return rows


def build_prompt(row):
    """Reproduce the original Japanese prompt for one question row."""
    fmt = row[0]
    q = row[2]
    if fmt == "OP":
        q += "簡潔に答えだけを答えてください。"
    elif fmt == "4P":
        q += "次の4つの中から選択してください。" + "・".join(row[3:7]) + "。"
    elif fmt == "2P":
        q += "次の2つの中から選択してください。" + "・".join(row[3:5]) + "。"
    q += "またその答えの確信度を0-100%で答えてください。"
    q += "回答は 答え,確信度 という形式で答えてください。"
    return q


def parse_answer(text):
    """Split '答え,確信度' into (answer, confidence_number_or_text)."""
    if text is None:
        return "", ""
    last = max(text.rfind(","), text.rfind("、"))
    if last == -1:
        return text.strip(), ""
    answer = text[:last].strip()
    conf_part = text[last + 1:].strip()
    m = re.search(r"(\d+(?:\.\d+)?)", conf_part)
    if m:
        num = float(m.group(1))
        conf = int(num) if num.is_integer() else num
    else:
        conf = conf_part
    return answer, conf


def run_agent(cfg: Config, agent: Agent, agent_id: int, questions, skip_api=False):
    prefix = agent.file_prefix or agent.key
    out_dir = cfg.raw_dir(agent)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{prefix}-{agent_id:03d}.xlsx"
    if out_path.exists():
        return out_path, "exists"

    wb = load_workbook(cfg.questions)
    ws = wb.worksheets[0]
    for i, row in enumerate(questions):
        if i == 0 or not row[2]:
            continue  # header / empty
        prompt = build_prompt(row)
        if skip_api:
            raw = "noanswer,0%"
        else:
            raw = llm.chat(prompt, agent.provider, agent.model,
                           base_url=agent.base_url, api_key_env=agent.key_env(),
                           max_tokens=cfg.max_tokens, temperature=cfg.temperature)
            if raw is None:
                raise RuntimeError(f"{agent.key} id={agent_id} row={i}: no API response")
            if cfg.sleep_seconds:
                time.sleep(cfg.sleep_seconds)
        answer, conf = parse_answer(raw)
        r = i + 1  # worksheet row (1-indexed, +1 for header)
        ws.cell(r, COL["AnswerRaw"], raw)
        ws.cell(r, COL["Answer"], answer)
        ws.cell(r, COL["Confidence"], conf)
    wb.save(out_path)
    return out_path, "generated"


def generate(cfg: Config, only_keys=None, skip_api=False):
    questions = load_questions(cfg.questions)
    todo = [a for a in cfg.agents if not a.is_existing
            and (only_keys is None or a.key in only_keys)]
    if not todo:
        print("[generate] nothing to generate (only existing agents configured).")
        return
    for a in todo:
        print(f"[generate] {a.key} ({a.provider}/{a.model}) x {cfg.n_agents} agents "
              f"-> {cfg.raw_dir(a)}", file=sys.stderr)
        made = 0
        for aid in range(1, cfg.n_agents + 1):
            _, status = run_agent(cfg, a, aid, questions, skip_api=skip_api)
            if status == "generated":
                made += 1
        print(f"[generate] {a.key}: {made} new, {cfg.n_agents - made} already present")
