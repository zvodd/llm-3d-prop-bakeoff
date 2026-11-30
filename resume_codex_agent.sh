#!/usr/bin/env bash
# resume_codex_agent.sh <slug> [max_attempts] — bakeoff runner for an OpenAI-sub model.
# Uses the Codex CLI natively: -m MUST precede `exec` (after exec it is ignored and
# the pinned profile model silently runs instead). Never route these through Claude
# Code — its auto-mode Bash classifier cannot approve a bridged OpenAI model.
set -uo pipefail

P="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$P/tools/env.sh"
CODEX="${CODEX:-codex}"
MODEL="${1:-}"
max="${2:-4}"
[[ -n "$MODEL" ]] || { echo "usage: resume_codex_agent.sh <gpt-model-id> [max]" >&2; exit 2; }

slug="${CODEX_SLUG:-${MODEL}}"
dir="$P/agents/$slug"
mkdir -p "$dir/recipes"

for ((a = 1; a <= max; a++)); do
  missing=$(python3 "$P/tools/missing.py" "$dir")
  if [[ -z "$missing" ]]; then echo "[$slug] COMPLETE"; exit 0; fi
  n=$(wc -w <<<"$missing")
  echo "[$slug] attempt $a/$max — $n prop(s) left"
  prompt="Read ../../BRIEF.md. IGNORE everything else in the list — build ONLY these props from ../../props.json, in this order: ${missing} . For each: write recipes/<id>.json then run python3 ../../tools/build_prop.py recipes/<id>.json . <id> . Do not commit anything; leave the files in place. When all are built, reply exactly: RESUME_DONE"
  rm -f "$dir/exit.code"
  (
    cd "$dir" || exit 1
    timeout "${AGENT_TIMEOUT:-10800}" "$CODEX" -m "$MODEL" exec \
      --dangerously-bypass-approvals-and-sandbox "$prompt" >> agent.log 2>&1
    echo $? > exit.code
  )
  rc=$(cat "$dir/exit.code" 2>/dev/null || echo "?")
  echo "[$slug] run exit=$rc"
  [[ "$rc" == "0" ]] || sleep 20
done
echo "[$slug] after $max attempts, still missing: $(python3 "$P/tools/missing.py" "$dir")"
exit 1
