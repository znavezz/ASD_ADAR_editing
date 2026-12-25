#!/usr/bin/env bash
# post_status.sh NAME [--figures-verified "how"]      report a passed run to GitHub
# post_status.sh --same-as OLD_SHA NEW_SHA            carry a passed run to a later commit
#
# Posts the commit status `paper-gate/rebuild` = success, which the paper gate requires before
# a pull request that changes code, inputs or frozen values may merge (docs/decisions/0015).
# Only ever posts success, and only when compare_run.sh passed for exactly that commit, or when
# NEW_SHA differs from an already-passed OLD_SHA in nothing a rebuild depends on.
#
# compare_run.sh builds the figures from the run's database and checks the pinned files that
# build writes; the status says so. A verdict written before it did carries no such check:
# for one, a commit that changes figures/ still needs --figures-verified "how". The text
# given with --figures-verified is added to the status in either case.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"
CONTEXT=paper-gate/rebuild
cd "$CODE"
repo=$(gh repo view --json nameWithOwner -q .nameWithOwner)
state_of() { gh api "repos/$repo/commits/$1/statuses" --jq "[.[] | select(.context == \"$CONTEXT\")][0].state // \"\""; }
# The head branch of every open pull request whose head commit is SHA. A pull request stacked on
# that commit contains it too, and its guard is not the one a status on SHA concerns.
heads_at() {   # SHA
  gh pr list --state open --limit 200 --json headRefName,headRefOid 2> /dev/null \
    | "$VERIFY_PYTHON" -c 'import json, sys
for pull in json.load(sys.stdin):
    if pull["headRefOid"] == sys.argv[1]:
        print(pull["headRefName"])' "$1" 2> /dev/null || true
}
post() {   # SHA DESCRIPTION
  gh api -X POST "repos/$repo/statuses/$1" -f state=success -f context="$CONTEXT" -f description="${2:0:140}" > /dev/null
  echo "posted $CONTEXT = success on ${1:0:7}: $2"
  local branch run found=0
  while read -r branch; do
    [[ -n "$branch" ]] || continue
    found=1
    run=$(gh run list --workflow paper-gate-guard.yml --branch "$branch" --limit 1 --json databaseId -q '.[0].databaseId' 2> /dev/null || true)
    if [[ -n "$run" ]] && gh run rerun "$run" > /dev/null 2>&1; then echo "guard check re-run requested for $branch"
    else echo "now re-run the guard check of $branch from its pull request page"; fi
  done < <(heads_at "$1")
  (( found )) || echo "no open pull request has ${1:0:7} as its head, so no guard check was re-run"
}

if [[ "${1:-}" == --same-as ]]; then
  [[ $# -eq 3 ]] || { echo "usage: $0 --same-as OLD_SHA NEW_SHA" >&2; exit 2; }
  old=$(git rev-parse "$2") new=$(git rev-parse "$3")
  [[ "$(state_of "$old")" == success ]] || { echo "${old:0:7} has no successful $CONTEXT status" >&2; exit 1; }
  "$VERIFY_PYTHON" scripts/gate/check_pr.py same-rebuild-inputs "$old" "$new" \
    || { echo "${new:0:7} differs from ${old:0:7} in what a rebuild depends on: rebuild it" >&2; exit 1; }
  post "$new" "same rebuild inputs as ${old:0:7}, which passed"
  exit 0
fi

[[ $# -ge 1 ]] || { echo "usage: $0 NAME [--figures-verified \"how\"]" >&2; exit 2; }
NAME=$1 figures=""
[[ "${2:-}" == --figures-verified ]] && figures=${3:?say how the figures were verified}
V=$VERIFY_ROOT/$NAME
[[ -f "$V/verdict.json" ]] || { echo "$NAME: no verdict.json; run compare_run.sh first" >&2; exit 1; }
sha=$(git -C "$V/code" rev-parse HEAD)
git -C "$V/code" diff --quiet HEAD || { echo "$NAME: tracked files in the run's checkout were modified; the run does not attest $sha" >&2; exit 1; }
"$VERIFY_PYTHON" - "$V/verdict.json" "$sha" <<'PY' || { echo "$NAME: the run did not pass for this commit" >&2; exit 1; }
import json
import sys
verdict = json.load(open(sys.argv[1]))
sys.exit(0 if verdict["passed"] and verdict["sha"] == sys.argv[2] else 1)
PY
built=$("$VERIFY_PYTHON" -c 'import json, sys; print(json.load(open(sys.argv[1])).get("figures_built_and_match_checksums", ""))' "$V/verdict.json")
base=$(git merge-base origin/main "$sha")
if [[ "$built" != True && -n "$(git diff --name-only "$base" "$sha" -- figures/ ':(exclude)figures/**/*.md' ':(exclude)figures/*.md')" && -z "$figures" ]]; then
  echo "$NAME: this commit changes figures/, and this run's comparison built no figure. Run compare_run.sh again, or verify the figures and pass --figures-verified \"how\"" >&2
  exit 1
fi
[[ "$built" == True ]] && what="the oracle, TableS1-S3 and the figures' pinned files" || what="the oracle and TableS1-S3"
post "$sha" "rebuild $NAME reproduces $what${figures:+; figures: $figures}"
