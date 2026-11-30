#!/usr/bin/env bash
# run_new_models.sh -- drive the five new models through the 26-prop bakeoff,
# one at a time (the Codex sub and the Claude sub both dislike concurrency), then
# summarise and rebuild the static site.
set -uo pipefail
P="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$P/tools/env.sh"
# GPT slugs dropped 2026-11-18: the ccgpt bridge is retired, GPT work goes to the codex CLI.
SLUGS=(claude-opus-5-5 claude-sonnet-5-5 claude-fable-5-2)

for s in "${SLUGS[@]}"; do
  echo "########## $s ##########"
  "$P/resume_agent.sh" "$s" 3
  n=$(ls "$P/agents/$s/props" 2>/dev/null | wc -l)
  echo "[orchestrator] $s -> $n prop dirs"
done

echo "[orchestrator] all five finished; summarising + rebuilding site"
python3 "$P/tools/summarize.py" --write
python3 "$P/tools/build_site.py"
echo "[orchestrator] DONE"
