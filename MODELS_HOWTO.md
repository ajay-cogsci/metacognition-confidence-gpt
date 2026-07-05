# Running the pipeline for models other than GPT

This guide explains the study's workflow and how to reproduce it **faithfully**
for any model (Claude, Gemini, an OpenRouter/HuggingFace model, or another
OpenAI model) and compare it against the original Human and GPT-4 data.

The changes were kept minimal and additive: the original GPT/Human analysis is
unchanged in spirit — every script now just reads the **list of agents** from
`0_config.R` instead of hardcoding "Human" and "GPT", so a new model flows
through all seven analyses as a third agent.

---

## 1. The experiment in one picture

```
                A_ChatGPT_data_generation/            1_raw_data/                 2..7/
Questions ─► run_chatgpt_single_agent.py ─► raw xlsx ─► tidy_*_to_long.R ─► long CSVs ─► analyses + figures
(20 Q x 3     (answer + confidence per            (fill  (Agent,AgentID,Cond,Qnum,
 formats)      of 60 trials)                       Correctness) Correctness/Confidence)
                     │
                     └─► grade_correctness.py fills the Correctness column (LLM-as-judge)
```

* **20 questions**, each asked in **3 formats**: `OP` open-ended, `4P`/`4c`
  four-choice, `2P`/`2c` two-choice → **60 trials per agent**.
* **One agent = one run = one xlsx file.** The authors ran **87** ChatGPT agents
  to mirror 87 human participants.
* Every trial produces an **answer**, a **confidence 0–100 %**, and a
  **correctness 0/1**.
* The analyses compare, per agent and per condition: accuracy, confidence, their
  correlation, confidence split by correct/incorrect, Type-2 AUROC, meta-I /
  meta-Ir², and the folded-X confidence-vs-discriminability curve.

### What changed vs. the original repo

| Area | Original | Now |
| --- | --- | --- |
| Answering model | OpenAI `gpt-4`, hardcoded | Any provider via env (`llm_client.py`) |
| Trials per run | capped at 2 (`if i > 2: break` dev guard) | all 60 (`AGENT_MAX_ROWS` optional) |
| Correctness | filled in manually | `grade_correctness.py` (LLM-as-judge) |
| Agents in analysis | Human + GPT hardcoded everywhere | driven by `0_config.R` (add rows) |
| Tidy step | GPT-specific script | generic `tidy_model_raw_to_long.R` |

Everything else (prompts, statistics, figures) is preserved.

---

## 2. Prerequisites

**Python** (generation + grading):

```sh
cd A_ChatGPT_data_generation
pip3 install -r requirements.txt      # openpyxl, requests
```

**R** (analysis) — install once in R:

```r
install.packages(c("readxl","openxlsx","dplyr","readr","ggplot2","patchwork",
                   "emmeans","afex","Epi","colorspace","tidyr","scales"))
```

**API keys** — copy `.env.example` to `.env` at the repo root and fill in the
keys you have. Both scripts auto-load `.env` (or you can `export` the vars).
Supported: `OPENAI_API_KEY`, `OPENROUTER_API_KEY`, `ANTHROPIC_API_KEY`,
`HF_TOKEN`.

---

## 3. Add the model to the config (once)

Edit `0_config.R` and make sure your model has a row in `AGENTS`:

```r
AGENTS <- data.frame(
  key   = c("Human",   "GPT",     "Claude"),   # "Claude" is the example
  label = c("Humans",  "GPT-4",   "Claude"),
  color = c("#1f77b4", "#ff7f0e", "#2ca02c"),
  dir   = c("human",   "gpt",     "claude"),
  shape = c(21,        24,        22),
  stringsAsFactors = FALSE
)
```

* `key` — internal id (also the folder name used for the raw sweep in folder 6).
* `dir` — subfolder of `1_raw_data/derived_data/<dir>/` for this model's long CSVs.
* You can add **more than one** model (add more rows) — every analysis will
  include all agents that have data.

---

## 4. Generate the model's responses

Set the backend (env or `.env`) and run the batch. Example for Claude:

```sh
cd A_ChatGPT_data_generation
export AGENT_PROVIDER=anthropic         # openai | openrouter | anthropic | huggingface
export AGENT_MODEL=claude-opus-4-8
export AGENT_OUTDIR=../1_raw_data/claude_raw
export AGENT_FILE_PREFIX=Claude

sh run_chatgpt_agents_batch.sh 1 87     # 87 agents -> Claude-001.xlsx .. Claude-087.xlsx
```

Notes on faithfulness:
* The **prompts are byte-for-byte the original Japanese prompts** — only the
  backend changed.
* **Temperature is not sent** by default (each provider's default is used),
  matching the original run which also did not set it. Set `AGENT_TEMPERATURE`
  to pin it if you want determinism across models.
* Choose the same **number of agents** (87) for a like-for-like comparison; use
  fewer for a quick pilot.
* Quick test without spending tokens: `SKIP_API_CALL=1 AGENT_MAX_ROWS=3 python3
  run_chatgpt_single_agent.py Questions_with_answer.xlsx 3 1`.

---

## 5. Grade correctness (LLM-as-judge)

The generation step only records the answer + confidence. Grade the answers
against the predefined `ModelAnswer` ground truth:

```sh
export JUDGE_PROVIDER=openai
export JUDGE_MODEL=gpt-4o                # a strong model is recommended
python3 grade_correctness.py ../1_raw_data/claude_raw
```

This fills the `Correctness` (1/0) column in each xlsx **in place**. Options:
`--out DIR` (write copies elsewhere), `--overwrite` (re-grade), `--dry-run`
(print judgements only). Preview the prompts/verdicts cheaply with
`JUDGE_SKIP=1 ... --dry-run`.

> The original study graded correctness by hand. LLM-as-judge is a reproducible
> approximation; for publication-grade results, spot-check a sample of the
> judge's 0/1 decisions (especially the open-ended `OP` trials).

---

## 6. Tidy raw xlsx → long CSVs

Open R with the repo as the working directory (run `0_open_this_first.R` in
RStudio, or `setwd()` to the repo root), then:

```r
# Human + original GPT (only needed once; already present in the repo)
source("1_raw_data/tidy_humans_raw_to_long.R")
source("1_raw_data/tidy_gpt_raw_to_long.R")

# Your model: set the four variables to match the config + generation, then run.
AGENT_KEY    <- "Claude"
RAW_DIR      <- "1_raw_data/claude_raw"
FILE_PATTERN <- "-[0-9]{3}\\.xlsx$"
OUT_SUBDIR   <- "claude"
source("1_raw_data/tidy_model_raw_to_long.R")
```

This writes `1_raw_data/derived_data/claude/{correctness,confidence}_long.csv`.

---

## 7. Run the analyses (in order)

Each script writes CSVs to its `derived_data/` and figures to its `figures/`.
Run them from the repo root, in this order (folder 3 depends on 2; folders 5/6/7
depend on the combined file written by folder 4):

```r
source("2_correct_rate_confidence/correct_rate_agent_mean.R")
source("2_correct_rate_confidence/confidence_agent_mean.R")
source("3_correlation_corr_conf/corr_conf_scatter_3.R")
source("4_conf_correct_vs_incorrect/conf_correct_vs_incorrect_3.R")   # writes all_correctness_confidence_long.csv
source("5_AUROC/Type2_AUROC_3.R")
source("6_meta_I/1_sweep_cutoff.R")        # slow: writes one CSV+PNG per agent/id/condition
source("6_meta_I/2_select_max_meta_I.R")
source("6_meta_I/3_summarize_meta_I.R")
source("7_folded-x/folded-x-pattern_4.R")
```

Each analysis automatically includes every agent in `0_config.R` that has a
`derived_data/<dir>/` folder; agents without data are skipped with a message, so
you can run the pipeline before all models are generated.

---

## 8. What "faithful and representational" means here

* **Same stimuli, same prompts, same statistics** as the paper.
* **Same design knobs** you should keep constant across models for a fair
  comparison: number of agents (87), 60 trials each, `max_tokens=300`,
  temperature policy, and the same judge model for grading every model.
* **Known approximation:** correctness grading is automated (the paper's was
  manual). Keep the judge model fixed and spot-check it.
* The condition column order in each raw file is `OP, 4P, 2P` (rows 1–20, 21–40,
  41–60); the tidy step maps these to `op/4c/2c`. Do not reorder the question
  file.
```
