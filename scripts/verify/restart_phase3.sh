#!/usr/bin/env bash
# restart_phase3.sh NAME [WORKERS] - restart a verification run's phase 3 with more BLAT workers.
#
# Safe only before phase 3's first write ("Inserting guides"), which comes after both BLAT
# passes; until then phase 3 has only read the database, so `--start_from guides` resumes from
# exactly the state phase 2 left. Refuses once that line is in the log. Touches only this run's
# processes and files; never a container.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"
[[ $# -ge 1 ]] || { echo "usage: $0 NAME [WORKERS]" >&2; exit 2; }
NAME=$1
require_db_host "$@"
V=$VERIFY_ROOT/$NAME
grep -q "=== Running Phase 3" "$V/run.log" || { echo "$NAME: not in phase 3 yet" >&2; exit 1; }
grep -q "Inserting guides" "$V/run.log" && { echo "$NAME: phase 3 has started writing; not restarting" >&2; exit 1; }
w=${2:-$(blat_workers)}
pid=$(pgrep -u "$(id -u)" -f "run_pipeline.py --env-file $V/verify.env" | head -1)
[[ -n "$pid" ]] || { echo "$NAME: run process not found" >&2; exit 1; }
pgid=$(ps -o pgid= -p "$pid" | tr -d ' ')
kill -TERM -- "-$pgid" 2>/dev/null || true
for _ in $(seq 1 30); do pgrep -g "$pgid" >/dev/null || break; sleep 1; done
pkill -KILL -g "$pgid" 2>/dev/null || true
mv "$V/run.log" "$V/run.phase1-2.log"
sed -i -E "s/^BLAT_WORKERS=.*/BLAT_WORKERS=$w/" "$V/verify.env"
echo "$(date -u +%FT%TZ) phase 3 restarted with BLAT_WORKERS=$w" >> "$V/run.started"
cd "$V/code"
launch_pipeline "$V" --start_from guides
echo "$NAME: phase 3 relaunched with $w BLAT workers"
