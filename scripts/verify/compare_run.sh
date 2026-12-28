#!/usr/bin/env bash
# compare_run.sh NAME - judge a finished verification run against the published state.
#
# Run on the database host. Read-only on the published database (default_transaction_read_only
# is enforced at the server for every query sent to it). Four checks:
#   1. TableS1-S3 exported from the run's database against the checksums committed in the
#      commit under test (tests/golden/oracle/artifacts.sha256)
#   2. the oracle (counts, `# expect` annotations, derived statistics) against the run's database
#   3. the figures, built from the run's database with the commit's own figure tree into
#      figures/ of the run directory: the build has to finish, and the pinned files it writes
#      (the snapshot, its manifest, the missense table) have to match the committed checksums
#   4. every table, run against published: row count, and a content fingerprint with and
#      without the id column (ids depend only on insertion order)
# The run PASSES when 1, 2 and 3 hold. 4 is reported, not judged: docs/decisions/0009 lists the
# differences that are expected there. Writes verdict.json into the run directory and exits
# non-zero on failure. Needs R with the packages of figures/R-packages.lock; about five minutes
# of the comparison are the figure build.
set -uo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"
[[ $# -eq 1 ]] || { echo "usage: $0 NAME" >&2; exit 2; }
NAME=$1
require_db_host "$@"
V=$VERIFY_ROOT/$NAME
[[ -f "$V/run.done" ]] || { echo "$NAME: the run has not finished (no $V/run.done)" >&2; exit 1; }
set -a; source "$V/verify.env"; set +a
RUN_PG=$POSTGRES_DOCKER_CONTAINER RUN_USER=$POSTGRES_USER RUN_DB=$POSTGRES_DB
PUB_PG=$(env_value POSTGRES_DOCKER_CONTAINER "$PUB_ENV")
PUB_USER=$(env_value POSTGRES_USER "$PUB_ENV") PUB_DB=$(env_value POSTGRES_DB "$PUB_ENV")
SHA=$(git -C "$V/code" rev-parse HEAD)
echo "== $NAME at ${SHA:0:7}: $(tr '\n' ' ' < "$V/run.done")"
run_ok=true; grep -q '^exit=0$' "$V/run.done" || { run_ok=false; echo "   the pipeline did not exit cleanly"; }

echo "-- 1. supplementary tables from the run's database"
cd "$V/code" && ln -sf "$V/verify.env" .env
tables_ok=true
"$VERIFY_PYTHON" scripts/export_tables.py --set all --format merged > "$V/export.log" 2>&1 || { tables_ok=false; echo "   export FAILED (see $V/export.log)"; }
for t in TableS1_Fixable_variants TableS2_Rescue_variants TableS3_Missense_optimization_variants; do
  want=$(grep "Output/$t.csv" "$V/code/tests/golden/oracle/artifacts.sha256" | cut -d' ' -f1)
  got=$(sha256sum "$V/code/Output/$t.csv" 2>/dev/null | cut -d' ' -f1)
  if [[ -n "$got" && "$want" == "$got" ]]; then echo "   $t: identical to the committed checksum"
  else tables_ok=false; echo "   $t: DIFFERS"; fi
done

echo "-- 2. oracle against the run's database"
oracle_ok=true
"$VERIFY_PYTHON" scripts/verify_counts.py verify --env-file "$V/verify.env" --skip-artifacts > "$V/oracle.log" 2>&1 || oracle_ok=false
echo "   $(tail -1 "$V/oracle.log")"
grep -E '^\s+- ' "$V/oracle.log" | head -20

echo "-- 3. figures from the run's database"
figures_ok=true
B=$V/figures
mkdir -p "$B"
# The run's own Hasura and its secret: both come from verify.env, sourced above.
( cd "$V/code" && ASD_PAPER_ROOT="$V/code" ASD_PAPER_OUT="$B/Output" ASD_PAPER_WORK="$B/Work" \
    ASD_ENV_FILE="$V/verify.env" ASD_HASURA_URL="$HASURA_URL" REGEN=1 \
    Rscript figures/run_all_figures.R ) > "$V/figures.log" 2>&1 \
  || { figures_ok=false; echo "   the figure build FAILED (see $V/figures.log)"; }
if $figures_ok; then
  echo "   built: $(cd "$B/Output/Figures" 2>/dev/null && ls *.png 2>/dev/null | tr '\n' ' ')"
  "$VERIFY_PYTHON" "$HERE/figure_pins.py" "$V/code" "$B" || figures_ok=false
fi

echo "-- 4. table by table, run against published (reported, not judged)"
SQL="SELECT string_agg(format('SELECT %L AS t, count(*) AS n, coalesce(sum(hashtext(x::text)::bigint),0) AS h, coalesce(sum(hashtext((to_jsonb(x) - ''id'')::text)::bigint),0) AS h_noid FROM public.%I x', tablename, tablename), ' UNION ALL ') FROM pg_tables WHERE schemaname='public'"
fingerprint() {   # container user db [ro]
  local opts=(); [[ "${4:-}" == ro ]] && opts=("${RO[@]}")
  local q; q=$(docker exec "${opts[@]}" "$1" psql -U "$2" -d "$3" -At -c "$SQL")
  docker exec "${opts[@]}" "$1" psql -U "$2" -d "$3" -At -F $'\t' -c "$q ORDER BY 1"
}
fingerprint "$PUB_PG" "$PUB_USER" "$PUB_DB" ro > "$V/fp_published.tsv"
fingerprint "$RUN_PG" "$RUN_USER" "$RUN_DB" > "$V/fp_run.tsv"
RUN_OK=$run_ok TABLES_OK=$tables_ok ORACLE_OK=$oracle_ok FIGURES_OK=$figures_ok "$VERIFY_PYTHON" - "$V" "$NAME" "$SHA" <<'PY'
import json
import os
import sys
from pathlib import Path

run_dir, name, sha = Path(sys.argv[1]), sys.argv[2], sys.argv[3]


def load(path: Path) -> dict[str, list[str]]:
    return {l.split("\t")[0]: l.rstrip("\n").split("\t")[1:] for l in path.read_text().splitlines() if l.strip()}


pub, run = load(run_dir / "fp_published.tsv"), load(run_dir / "fp_run.tsv")
same = same_apart_from_ids = 0
differing: list[str] = []
for t in sorted(set(pub) | set(run)):
    a, b = pub.get(t), run.get(t)
    if a == b:
        same += 1
    elif a and b and a[0] == b[0] and a[2] == b[2]:
        same_apart_from_ids += 1
        print(f"   {t}: same rows, ids assigned differently")
    else:
        differing.append(t)
        print(f"   {t}: published {a[0] if a else 'absent'} rows, run {b[0] if b else 'absent'} rows"
              + (", same count, different content" if a and b and a[0] == b[0] else ""))
total = len(set(pub) | set(run))
print(f"   {same} of {total} tables identical including ids; {same_apart_from_ids} identical apart from ids")
flags = {k: os.environ[k] == "true" for k in ("RUN_OK", "TABLES_OK", "ORACLE_OK", "FIGURES_OK")}
verdict = {
    "name": name, "sha": sha, "passed": all(flags.values()),
    "pipeline_exit_clean": flags["RUN_OK"], "tables_match_checksums": flags["TABLES_OK"],
    "oracle_agrees": flags["ORACLE_OK"], "figures_built_and_match_checksums": flags["FIGURES_OK"],
    "tables": {"total": total, "identical": same, "identical_apart_from_ids": same_apart_from_ids,
               "differing": differing},
}
(run_dir / "verdict.json").write_text(json.dumps(verdict, indent=2) + "\n")
print(f"== {name}: {'PASSED' if verdict['passed'] else 'FAILED'} (verdict.json written)")
sys.exit(0 if verdict["passed"] else 1)
PY
