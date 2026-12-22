# Sourced by the scripts in this directory: the paths and guards they share.
#
# Nothing here is machine-specific. The three locations a verification run needs come from
# verify.local.env in the main checkout (template: scripts/verify/verify.local.env.example), or
# from the environment:
#   VERIFY_ROOT      where runs live, one directory per run
#   VERIFY_DB_LOCAL  local disk for the throwaway databases (shared storage more than doubles phase 2)
#   VERIFY_PYTHON    the interpreter of the project's environment
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
CODE=$(git -C "$HERE" rev-parse --show-toplevel)                        # the checkout these scripts run from
MAIN=$(cd "$HERE" && cd "$(git rev-parse --git-common-dir)/.." && pwd)   # the main checkout: .env, Resources/, Output/
CONF=${VERIFY_CONF:-$MAIN/verify.local.env}
# The environment wins over the file, so one run can be pointed elsewhere without editing it.
if [[ -f "$CONF" ]]; then
  while IFS='=' read -r key value; do
    [[ "$key" =~ ^VERIFY_[A-Z_]+$ && -z "${!key:-}" ]] && export "$key=$value"
  done < "$CONF"
fi
: "${VERIFY_ROOT:?set VERIFY_ROOT in $CONF (see scripts/verify/verify.local.env.example)}"
: "${VERIFY_DB_LOCAL:?set VERIFY_DB_LOCAL in $CONF (see scripts/verify/verify.local.env.example)}"
: "${VERIFY_PYTHON:?set VERIFY_PYTHON in $CONF (see scripts/verify/verify.local.env.example)}"
PUB_ENV=$MAIN/.env
RO=(-e "PGOPTIONS=-c default_transaction_read_only=on")   # every query to the published database carries this

env_value() { grep -E "^$1=" "$2" | tail -1 | cut -d= -f2-; }

# The database stack runs on one host only (docs/decisions/0006).
require_db_host() {
  local host; host=$(env_value ASD_DB_HOST "$PUB_ENV")
  [[ "$(hostname -s)" == "$host" ]] || { echo "run this on $host: ssh $host 'cd $CODE && $0 $*'" >&2; exit 1; }
}

# BLAT is CPU-bound and each process holds the genome in memory: 5.1 GB measured (2026-12-22).
# As many workers as free memory allows at 6 GB each after 60 GB of headroom, between 16 and 48.
blat_workers() {
  local avail w; avail=$(awk '/MemAvailable/ {print int($2/1048576)}' /proc/meminfo)
  w=$(( (avail - 60) / 6 )); (( w > 48 )) && w=48; (( w < 16 )) && w=16; echo "$w"
}

# One rebuild at a time. Phase 3 runs BLAT with up to 48 workers of about 5 GB each, 245 GB for
# one rebuild, and the worker count is fixed when a run is launched, before any other run has
# reached BLAT. The host has 503 GB and other people use it. Five rebuilds at once ran it out of
# memory on 2026-12-22, and so did two later the same day: the kernel killed BLAT workers and
# other people's session processes (issue #36). So a second run is refused while one is
# unfinished. A run directory with run.started and no run.done counts as running; remove or
# finish a dead one. VERIFY_MAX_RUNS raises the limit on a host with the memory for it.
refuse_if_host_full() {
  local limit=${VERIFY_MAX_RUNS:-1} running=() d
  for d in "$VERIFY_ROOT"/*/; do
    [[ -f "$d/run.started" && ! -f "$d/run.done" ]] && running+=("$(basename "$d")")
  done
  (( ${#running[@]} < limit )) && return 0
  echo "${#running[@]} rebuilds are unfinished under $VERIFY_ROOT (${running[*]}); at most $limit at a time" >&2
  exit 1
}

# Untracked inputs are linked into a worktree's Resources/ one by one: the directory itself is
# tracked (manifest, checksums), so a single link would land inside it as Resources/Resources.
link_resources() {
  local f; for f in "$MAIN"/Resources/*; do [[ -e "$1/Resources/$(basename "$f")" ]] || ln -s "$f" "$1/Resources/"; done
}

# Start the pipeline detached, so it outlives the shell and the ssh session that launched it.
launch_pipeline() {   # RUN_DIR [extra run_pipeline.py arguments]
  local v=$1; shift
  setsid nohup bash -c "'$VERIFY_PYTHON' scripts/run_pipeline.py --env-file '$v/verify.env' $* > '$v/run.log' 2>&1; echo exit=\$? > '$v/run.done'; date -u +'finished %F %T UTC' >> '$v/run.done'" < /dev/null > /dev/null 2>&1 &
}
