#!/usr/bin/env bash
# finish_bakeoff.sh -- drive every agent to completion, retrying the ones that
# died (free-tier rate limits). Run after run_bakeoff.sh, or on its own.
set -uo pipefail
P="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$P/tools/env.sh"
SLUGS=(solar-mini4-free step-3.7-flash-free longcat-2.5-free carbon-4 deepseek-flash haiku-5.5)

for round in 1 2 3 4; do
  allok=1
  for s in "${SLUGS[@]}"; do
    miss=$(python3 "$P/tools/missing.py" "$P/agents/$s" 2>/dev/null)
    if [[ -n "$miss" ]]; then
      allok=0
      echo "[finish] round $round — $s has $(wc -w <<<"$miss") left"
      "$P/resume_agent.sh" "$s" 2 || true
    fi
  done
  if [[ $allok -eq 1 ]]; then echo "[finish] all agents complete"; break; fi
  sleep 45
done

python3 "$P/tools/summarize.py" --write
