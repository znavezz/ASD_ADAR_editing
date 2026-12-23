#!/usr/bin/env bash
# rerun_phase3.sh NAME REF SOURCE_RUN - phase 3 of REF on the database of a finished run.
#
# Reuses SOURCE_RUN's throwaway stack, whose phases 1-2 are already built, so a phase 3 change
# is tested in about two hours instead of three and a half. SOURCE_RUN's phase 3 results are replaced:
# only use a run whose comparison is already recorded. Valid only when REF and SOURCE_RUN's
# commit do not differ in phases 1-2. Run on the database host.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"
[[ $# -eq 3 ]] || { echo "usage: $0 NAME REF SOURCE_RUN" >&2; exit 2; }
NAME=$1 REF=$2 SRC=$3
require_db_host "$@"
refuse_if_host_full
V=$VERIFY_ROOT/$NAME
[[ -e "$V" ]] && { echo "$V already exists" >&2; exit 1; }
[[ -f "$VERIFY_ROOT/$SRC/run.done" ]] || { echo "$SRC has not finished" >&2; exit 1; }
mkdir -p "$V/Work"
git -C "$MAIN" worktree add -q --detach "$V/code" "$REF"
link_resources "$V/code"
w=$(blat_workers)
umask 077
sed -E -e "s/^BLAT_WORKERS=.*/BLAT_WORKERS=$w/" -e '/^WORK_DIR=/d' "$VERIFY_ROOT/$SRC/verify.env" > "$V/verify.env"
printf '\nWORK_DIR=%s\n' "$V/Work" >> "$V/verify.env"   # this run's own working files; SOURCE_RUN's are left alone
echo "NEIGHBOR_DRILL_GTF=$MAIN/Resources/Homo_sapiens.GRCh37.87.gtf.gz" >> "$V/verify.env"
echo "$NAME: $REF at $(git -C "$V/code" log --oneline -1), on $SRC's stack, BLAT_WORKERS=$w" | tee "$V/run.started"
cd "$V/code"
bash reset_db.sh --before 3 --env-file "$V/verify.env" > "$V/reset.log" 2>&1
tail -3 "$V/reset.log"
launch_pipeline "$V" --start_from guides
echo "$NAME: phase 3 launched"
