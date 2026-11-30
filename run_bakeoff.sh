#!/usr/bin/env bash
# run_bakeoff.sh -- one Claude Code agent per FREE Nous model, each in its own
# subfolder under agents/, each building the FULL prop list from props.json.
#
#   ./run_bakeoff.sh
#
# Env: CCNOUS=<launcher path>  AGENT_TIMEOUT=<seconds, default 10800>
set -uo pipefail

P="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$P/tools/env.sh"
CC="${CCNOUS:-ccnous}"
AGENT_TIMEOUT="${AGENT_TIMEOUT:-10800}"

# slug : model-id   (free tier, plus the paid reference models for comparison)
AGENTS=(
  "solar-mini4-free:upstage/solar-mini4:free"
  "step-3.7-flash-free:stepfun/step-3.7-flash:free"
  "longcat-2.5-free:meituan/longcat-2.5:free"
  "carbon-4:google/gemini-4-carbon"
  "deepseek-flash:deepseek/deepseek-v4.1-flash"
  "haiku-5.5:anthropic/claude-haiku-5.5"
)

PROMPT='Read ../../BRIEF.md and follow it exactly. Build every prop listed in ../../props.json, in order, one at a time, here in this folder, using: python3 ../../tools/build_prop.py recipes/<prop_id>.json . <prop_id>. Do not stop until built.jsonl has one line for every prop. Then reply with exactly: ALL_DONE <built>/<total>'

cd "$P" || exit 1
mkdir -p agents

echo "[bakeoff] starting ${#AGENTS[@]} agents (timeout ${AGENT_TIMEOUT}s each)"
pids=()
for entry in "${AGENTS[@]}"; do
  slug="${entry%%:*}"; model="${entry#*:}"
  dir="$P/agents/$slug"
  mkdir -p "$dir/recipes"
  rm -f "$dir/exit.code"
  echo "[bakeoff]   $slug <- $model"
  (
    cd "$dir" || exit 1
    timeout "$AGENT_TIMEOUT" "$CC" "$model" -p "$PROMPT" \
      --permission-mode bypassPermissions > agent.log 2>&1
    echo $? > exit.code
  ) &
  pids+=($!)
done

echo "[bakeoff] pids: ${pids[*]}"
fail=0
for pid in "${pids[@]}"; do
  wait "$pid" || fail=1
done
echo "[bakeoff] all agents exited"

python3 "$P/tools/summarize.py" --write
exit $fail
