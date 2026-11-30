#!/usr/bin/env bash
# resume_agent.sh <slug> [max_attempts]
#   Re-drive ONE free-model agent so it finishes only the props it has not built.
#   Used to recover an agent that died (e.g. free-tier 429 fair-share limit).
#   Appends to the same built.jsonl; never rebuilds props already recorded.
set -uo pipefail

P="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$P/tools/env.sh"
CCNOUS="${CCNOUS:-ccnous}"
CCCLAUDE="${CCCLAUDE:-$P/ccclaude}"
AGENT_TIMEOUT="${AGENT_TIMEOUT:-10800}"

slug="${1:-}"; max="${2:-4}"
case "$slug" in
  solar-mini4-free)    model="upstage/solar-mini4:free" ; CC="$CCNOUS" ;;
  step-3.7-flash-free) model="stepfun/step-3.7-flash:free" ; CC="$CCNOUS" ;;
  longcat-2.5-free)    model="meituan/longcat-2.5:free" ; CC="$CCNOUS" ;;
  hy4-flash)           model="tencent/hy4-flash:free" ; CC="$CCNOUS" ;;
  gemini-neon)         model="google/gemini-4-neon" ; CC="$CCNOUS" ;;
  carbon-4)            model="google/gemini-4-carbon" ; CC="$CCNOUS" ;;
  deepseek-flash)      model="deepseek/deepseek-v4.1-flash" ; CC="$CCNOUS" ;;
  haiku-5.5)           model="anthropic/claude-haiku-5.5" ; CC="$CCNOUS" ;;
  # --- user's own Claude subscription (NOT the Nous gateway) ---
  claude-opus-5-5)     model="claude-opus-5-5" ; CC="$CCCLAUDE" ;;
  claude-sonnet-5-5)   model="claude-sonnet-5-5" ; CC="$CCCLAUDE" ;;
  claude-fable-5-2)    model="claude-fable-5-2" ; CC="$CCCLAUDE" ;;
  # --- GPT: no longer routed through Claude Code (retired 2026-11-18, ccgpt gone) ---
  gpt-*) echo "GPT models do not run through Claude Code — use the codex CLI (skill: code-task-delegation)" >&2; exit 3 ;;
  *) echo "unknown slug '$slug'" >&2; exit 2 ;;
esac

dir="$P/agents/$slug"
mkdir -p "$dir/recipes"

for ((a = 1; a <= max; a++)); do
  missing=$(python3 "$P/tools/missing.py" "$dir")
  if [[ -z "$missing" ]]; then echo "[$slug] COMPLETE"; exit 0; fi
  n=$(wc -w <<<"$missing")
  echo "[$slug] attempt $a/$max — $n prop(s) left"
  prompt="Read ../../BRIEF.md. IGNORE everything else in the list — build ONLY these props from ../../props.json, in this order: ${missing} . For each: write recipes/<id>.json then run python3 ../../tools/build_prop.py recipes/<id>.json . <id> . When all of them are built, reply exactly: RESUME_DONE"
  rm -f "$dir/exit.code"
  (
    cd "$dir" || exit 1
    timeout "$AGENT_TIMEOUT" "$CC" "$model" -p "$prompt" \
      --permission-mode bypassPermissions >> agent.log 2>&1
    echo $? > exit.code
  )
  rc=$(cat "$dir/exit.code" 2>/dev/null || echo "?")
  echo "[$slug] run exit=$rc"
  if tail -60 "$dir/agent.log" | grep -q "429"; then
    echo "[$slug] rate-limited (429) — backing off 150s"
    sleep 150
  fi
  [[ "$rc" == "0" ]] || sleep 20
done

echo "[$slug] after $max attempts, still missing: $(python3 "$P/tools/missing.py" "$dir")"
exit 1
