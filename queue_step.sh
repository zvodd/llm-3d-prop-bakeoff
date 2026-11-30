#!/usr/bin/env bash
# queue_step.sh -- wait until every OTHER agent has finished, then retry step.
#
# step-3.7-flash-free never got a single token through (6 x 429 fair-share limit).
# That limit is demand-based, so the retry is worth making once the other agents
# have stopped competing for capacity. This supervisor idles until the others are
# done, then drives step with long backoff.
#
#   ./queue_step.sh [max_attempts] [backoff_seconds]
set -uo pipefail

P="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$P/tools/env.sh"
TARGET=step-3.7-flash-free
MAX_ATTEMPTS="${1:-4}"
BACKOFF="${2:-600}"
MAX_WAIT="${MAX_WAIT:-14400}"   # give up waiting after 4h

# Any of these still alive => the "rest" are not finished.
other_busy() {
  pgrep -f 'resume_agent\.sh (carbon-4|deepseek-flash|haiku-5\.5|solar-mini4-free|longcat-2\.5-free)' >/dev/null 2>&1 && return 0
  pgrep -f '[c]laude -p' >/dev/null 2>&1 && return 0
  return 1
}

echo "[queue] $(date '+%T') waiting for the other agents to finish (max ${MAX_WAIT}s)"
waited=0
while other_busy; do
  if (( waited >= MAX_WAIT )); then
    echo "[queue] gave up waiting after ${waited}s — proceeding with the retry anyway"
    break
  fi
  sleep 30
  waited=$((waited + 30))
done
echo "[queue] $(date '+%T') others are done (waited ${waited}s)"

if [[ -z "$(python3 "$P/tools/missing.py" "$P/agents/$TARGET" 2>/dev/null)" ]]; then
  echo "[queue] $TARGET already complete — nothing to do"
  exit 0
fi

for ((i = 1; i <= MAX_ATTEMPTS; i++)); do
  echo "[queue] $(date '+%T') retry $i/$MAX_ATTEMPTS for $TARGET"
  if "$P/resume_agent.sh" "$TARGET" 2; then
    echo "[queue] $(date '+%T') $TARGET COMPLETE"
    python3 "$P/tools/summarize.py" --write
    exit 0
  fi
  n=$(python3 "$P/tools/missing.py" "$P/agents/$TARGET" | wc -w)
  echo "[queue] $(date '+%T') still $n short; backing off ${BACKOFF}s"
  sleep "$BACKOFF"
done

echo "[queue] $(date '+%T') $TARGET still incomplete after $MAX_ATTEMPTS attempts"
python3 "$P/tools/summarize.py" --write
exit 1
