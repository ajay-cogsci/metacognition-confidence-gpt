#!/bin/sh
# Generate response data for a range of agents (one xlsx file each).
# The answering model is selected via environment variables (or a .env file),
# so this same script works for GPT, Claude, Gemini, HF models, etc.:
#
#   export AGENT_PROVIDER=anthropic
#   export AGENT_MODEL=claude-opus-4-8
#   export AGENT_OUTDIR=1_raw_data/claude_raw
#   export AGENT_FILE_PREFIX=Claude
#   sh run_chatgpt_agents_batch.sh 1 87
#
# With no AGENT_* variables set it reproduces the original OpenAI gpt-4 run.
[ $# -eq 2 ] || { echo "Usage: $0 START END" >&2; exit 2; }
START=$1; END=$2
XLSX="Questions_with_answer.xlsx"
NROWS=5
mkdir -p raw_responses

echo "Backend: provider=${AGENT_PROVIDER:-openai} model=${AGENT_MODEL:-gpt-4} outdir=${AGENT_OUTDIR:-raw_responses}"

for id in $(awk "BEGIN{for(i=$START;i<=$END;i++)print i}"); do
  echo "Running id=$id"
  python3 run_chatgpt_single_agent.py "$XLSX" "$NROWS" "$id" || { echo "failed id=$id" >&2; exit 1; }
  sleep 10
done

echo "All done."