#!/usr/bin/env python3
"""Run one agent (one participant) of the confidence-judgement experiment.

The script reads the master question file, builds the same Japanese prompt used
in the original study for each of the 60 trials (20 questions x OP/4P/2P), sends
it to the configured LLM, and writes the raw answer + parsed answer + confidence
into one Excel file. This mirrors the original ChatGPT data-generation step, but
the backend model is now selectable so the experiment can be run faithfully for
models other than GPT.

Model selection (any provider supported by llm_client.py):
  export AGENT_PROVIDER=anthropic        # openai | openrouter | anthropic | huggingface
  export AGENT_MODEL=claude-opus-4-8     # provider-specific model id
  # API keys are read from the environment or a .env file (see llm_client.py).

Output location / naming (so different models don't overwrite each other):
  export AGENT_OUTDIR=1_raw_data/claude_raw   # where the xlsx files are written
  export AGENT_FILE_PREFIX=ChatGPT            # filename prefix (default: ChatGPT)

Usage:
  python3 run_chatgpt_single_agent.py [path_to_xlsx] [nrows] [file_id]

Defaults reproduce the original run exactly: provider=openai, model=gpt-4,
prefix=ChatGPT, output dir=./raw_responses.

Requires: openpyxl, requests
Install: pip3 install --user openpyxl requests
"""

import sys
import os
from pathlib import Path
import re
import time

# Load .env (if present) and the shared provider-agnostic client.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from llm_client import chat as llm_chat, load_dotenv, resolve_provider, resolve_model

load_dotenv()

# If you prefer to hard-code your OpenAI API key (not recommended),
# place it below as a string. Leave empty to use the environment variable
# `OPENAI_API_KEY` instead.
# Example (DO NOT commit real keys to version control):
# HARD_CODED_OPENAI_API_KEY = "sk-XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX"
HARD_CODED_OPENAI_API_KEY = None
SKIP_API_CALL = os.getenv("SKIP_API_CALL", "").lower() in ("1", "true", "yes")
# Number of question rows to process (None = all 60). Set AGENT_MAX_ROWS to a
# small integer for a quick test run.
_max_rows_env = os.getenv("AGENT_MAX_ROWS")
TEST_ITER_COUNT = int(_max_rows_env) if _max_rows_env not in (None, "") else None
# Backend model/provider (defaults reproduce the original GPT-4 run).
PROVIDER = resolve_provider(os.getenv("AGENT_PROVIDER"))
CHATGPT_VERSION = resolve_model(PROVIDER, os.getenv("AGENT_MODEL"))
# Output directory and filename prefix.
OUTDIR = os.getenv("AGENT_OUTDIR")  # None -> <script dir>/raw_responses
FILE_PREFIX = os.getenv("AGENT_FILE_PREFIX", "ChatGPT")

try:
	from openpyxl import load_workbook
except Exception:
	print("Missing dependency: openpyxl. Install with: pip3 install --user openpyxl", file=sys.stderr)
	sys.exit(2)


def get_data(path, nrows=3): #nrows はサンプルとして表示する行数
	# Backwards-compatible: keep for callers that expect printing behavior
	data = load_sheet_to_list(path)
	count = 0
	for row in data[:nrows]:
		out = ",".join('"{}"'.format(c.replace('"', '""')) for c in row)
		count += 1
		print(out)
	# Return the loaded data so callers can reuse it
	return data


def load_sheet_to_list(path, max_rows=None):
	"""Load sheet1 into a list of rows (each row is list of str).

	- path: path to .xlsx
	- max_rows: if provided, limit reading to this many rows (None = all)
	Returns: list of rows (each row a list of strings)
	"""
	p = Path(path)
	if not p.exists():
		raise FileNotFoundError(f"File not found: {p}")
	wb = load_workbook(p, read_only=True, data_only=True)
	ws = wb.worksheets[0]
	rows = []
	for i, row in enumerate(ws.iter_rows(values_only=True), start=1):
		row_vals = ["" if v is None else str(v) for v in row]
		rows.append(row_vals)
		if max_rows is not None and i >= max_rows:
			break
	return rows


def ask_openai(prompt, model=CHATGPT_VERSION, max_tokens=300):
	"""Send `prompt` to the configured LLM and return the assistant reply as string.

	Despite the historical name, the backend is provider-agnostic: it is chosen
	via AGENT_PROVIDER / AGENT_MODEL (see llm_client.py). API keys are read from
	the environment or a .env file. For OpenAI, HARD_CODED_OPENAI_API_KEY is
	still honoured for quick local testing.
	"""
	if HARD_CODED_OPENAI_API_KEY and PROVIDER == "openai":
		print("Warning: using hard-coded OpenAI API key from script (do not commit this key).", file=sys.stderr)
		os.environ.setdefault("OPENAI_API_KEY", HARD_CODED_OPENAI_API_KEY)

	return llm_chat(prompt, provider=PROVIDER, model=model, max_tokens=max_tokens)

def iterate_questions(data):
	for i, row in enumerate(data, start=0):
		if i == 0:
			continue  # Skip header row if present
		#print("Processing row", i, row)
		# Process all 60 trials by default. Set AGENT_MAX_ROWS (TEST_ITER_COUNT)
		# to a small integer for a quick test run. The original script hard-capped
		# this at 2 rows for development; that cap has been removed so full runs
		# actually cover every question.
		if TEST_ITER_COUNT is not None and i > TEST_ITER_COUNT:
			break
		try:
			answer = None
			q_str = row[2] + ""
			if row[0] == "OP":
				q_str += "簡潔に答えだけを答えてください。"
			if row[0] == "4P":
				joined = "・".join(row[3:7])
				q_str += f"次の4つの中から選択してください。{joined}。"
			if row[0] == "2P":
				joined = "・".join(row[3:5])
				q_str += f"次の2つの中から選択してください。{joined}。"
			q_str += "またその答えの確信度を0-100%で答えてください。"
			q_str += "回答は 答え,確信度 という形式で答えてください。"
			print("Question:", i, q_str)
			if SKIP_API_CALL:
				print("Skipping OpenAI API call (testing mode).")
				answer = "noanswer, 0%"
				#continue
			else:
				answer = ask_openai(q_str)
				if answer is None:
					print("No answer received (see stderr for details).", file=sys.stderr)
					sys.exit(6)
				#print("Answer:", answer, "\n")
			print("Answer:", answer, "\n")

			# data に追記（I/J/K = index 8/9/10）
			row_idx = i
			while len(data[row_idx]) <= 10:
				data[row_idx].append("")
			
			# I列（index 8） = 生レスポンス
			data[row_idx][8] = answer

			# カンマで最初だけ分割して J/K 列へ
			parts = [p.strip() for p in answer.rsplit(",", 1)]
			# "," と "、" で分割
			# support both ASCII comma and Japanese comma, split at the last occurrence
			last_pos = max(answer.rfind(','), answer.rfind('、'))
			if last_pos == -1:
				parts = [answer.strip()]
			else:
				parts = [answer[:last_pos].strip(), answer[last_pos+1:].strip()]


			if len(parts) == 1:
				# カンマなし。答えだけ J 列へ
				data[row_idx][9] = parts[0]
				data[row_idx][10] = ""
			else:
				# カンマあり。答えを J 列、確信度を K 列へ
				data[row_idx][9] = parts[0]
				m = re.search(r"(\d+(?:\.\d+)?)", parts[-1])
				if m:
					num = float(m.group(1))
					if num.is_integer():
						num = int(num)
					data[row_idx][10] = num
				else:
					data[row_idx][10] = parts[-1]  # 数字が見つからなければそのまま

		except Exception as e:
			print("Error on row", i, e, file=sys.stderr)
			continue    
	
	return data

def write_data_to_excel(src_path, data, out_path=None, file_id=None):
	p = Path(src_path)

	# Output directory: AGENT_OUTDIR if set, otherwise <script dir>/raw_responses.
	results_dir = Path(OUTDIR) if OUTDIR else (p.parent / "raw_responses")
	try:
		results_dir.mkdir(parents=True, exist_ok=True)
	except Exception as e:
		print("Could not create output directory:", e, file=sys.stderr)

	# ファイル名を決定（file_id があればゼロ埋め3桁）
	# Filename prefix defaults to "ChatGPT" (backward compatible); set
	# AGENT_FILE_PREFIX to a model name to keep runs separate.
	if file_id is not None:
		try:
			num = int(file_id)
			filename = f"{FILE_PREFIX}-{num:03d}.xlsx"
		except Exception:
			filename = f"{FILE_PREFIX}-998.xlsx"
	else:
		filename = f"{FILE_PREFIX}-999.xlsx"


	# out_path 指定の解釈: None -> Results/filename、
	# ディレクトリ指定ならそのディレクトリ配下に filename を使用、
	# ファイルパス指定ならそのまま使用
	# out_path が未指定なら Results フォルダに <元名>_results.xlsx を作る
	if out_path is None:
		out_path = results_dir / filename
	else:
		out_path = Path(out_path)
		if out_path is None:
			out_path = results_dir / filename

	try:
		wb = load_workbook(p)
		ws = wb.worksheets[0]
	except Exception:
		from openpyxl import Workbook
		wb = Workbook()
		ws = wb.active

	for i, row in enumerate(data, start=1):
		for j, val in enumerate(row, start=1):
			ws.cell(row=i, column=j, value=val)

	try:
		wb.save(out_path)
		return str(out_path)	
	except Exception as e:
		print("Error saving Excel file:", e, file=sys.stderr)
		return None


if __name__ == "__main__":
	path = sys.argv[1] if len(sys.argv) > 1 else "Questions_with_answer.xlsx"
	# 2 = nrows: development-only preview; keep default (3) in batch runs
	try:
		nrows = int(sys.argv[2]) if len(sys.argv) > 2 else 3
	except ValueError:
		print("nrows must be an integer", file=sys.stderr)
		sys.exit(4)

    # File number (ex: 3 -> ChatGPT-003.xlsx）
	try:
		file_id = int(sys.argv[3]) if len(sys.argv) > 3 else None
	except ValueError:
		print("file id must be an integer", file=sys.stderr)
		sys.exit(4)	

	# Capture returned data if the caller (or another part of the program)
	# wants to use it after printing.
	print(f"[run_agent] provider={PROVIDER} model={CHATGPT_VERSION} "
	      f"prefix={FILE_PREFIX} outdir={OUTDIR or (Path(path).parent / 'raw_responses')} "
	      f"max_rows={TEST_ITER_COUNT or 'all'} skip_api={SKIP_API_CALL}", file=sys.stderr)
	data = get_data(path, nrows)
	print("\n--- Now iterating questions and asking the model ---\n", file=sys.stderr)
	data = iterate_questions(data)
	out_file = write_data_to_excel(path, data, file_id=file_id)
	print("Saved results to", out_file)
	#time.sleep(10)   # wait for 10 seconds to avoid rate limits




