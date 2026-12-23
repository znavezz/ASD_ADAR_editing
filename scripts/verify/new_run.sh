#!/usr/bin/env bash
# new_run.sh NAME REF PG_PORT HASURA_PORT
#
# A full pipeline run of REF (a branch or commit) into its own throwaway stack, on the database
# host. Everything lives under $VERIFY_ROOT/NAME: a detached worktree of REF, an empty data
# directory, an output and a work directory, and an env file derived from .env.test with its own compose
# project, container names and ports. The published and scratch stacks are never addressed.
# Writes run.started, run.log and, at the end, run.done. About three and a half hours.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"
[[ $# -eq 4 ]] || { echo "usage: $0 NAME REF PG_PORT HASURA_PORT" >&2; exit 2; }
NAME=$1 REF=$2 PGP=$3 HP=$4
require_db_host "$@"
refuse_if_host_full
V=$VERIFY_ROOT/$NAME
[[ -e "$V" ]] && { echo "$V already exists" >&2; exit 1; }
DB_LOCAL=$VERIFY_DB_LOCAL/$NAME
mkdir -p "$DB_LOCAL/postgres" "$V/Output" "$V/Work"; ln -s "$DB_LOCAL" "$V/db"
git -C "$MAIN" worktree add -q --detach "$V/code" "$REF"
link_resources "$V/code"
umask 077
sed -E \
  -e "s#^RESOURCES=.*#RESOURCES=$MAIN/Resources#" \
  -e "s#^OUTPUT_DIR=.*#OUTPUT_DIR=$V/Output#" \
  -e "s#^WORK_DIR=.*#WORK_DIR=$V/Work#" \
  -e "s#^DB_DIR=.*#DB_DIR=$DB_LOCAL#" \
  -e "s#^COMPOSE_PROJECT_NAME=.*#COMPOSE_PROJECT_NAME=asd_adar_verify_$NAME#" \
  -e "s#^POSTGRES_DOCKER_CONTAINER=.*#POSTGRES_DOCKER_CONTAINER=asd_adar_postgres_v$NAME#" \
  -e "s#^HASURA_DOCKER_CONTAINER=.*#HASURA_DOCKER_CONTAINER=asd_adar_hasura_v$NAME#" \
  -e "s#^POSTGRES_PORT=.*#POSTGRES_PORT=$PGP#" \
  -e "s#^GRAPHQL_PORT=.*#GRAPHQL_PORT=$HP#" \
  -e "s#^BLAT_WORKERS=.*#BLAT_WORKERS=$(blat_workers)#" \
  "$MAIN/.env.test" > "$V/verify.env"
# A local .env.test written before WORK_DIR existed has no line for the rule above to rewrite.
grep -q '^WORK_DIR=' "$V/verify.env" || printf '\nWORK_DIR=%s\n' "$V/Work" >> "$V/verify.env"
cd "$V/code"
set -a; source "$V/verify.env"; set +a
docker compose -p "asd_adar_verify_$NAME" --env-file "$V/verify.env" -f "$V/code/docker-compose.yml" up -d >/dev/null 2>&1
for _ in $(seq 1 60); do
  docker exec "$POSTGRES_DOCKER_CONTAINER" pg_isready -U "$POSTGRES_USER" >/dev/null 2>&1 && break; sleep 2
done
echo "$NAME: $REF at $(git -C "$V/code" log --oneline -1), stack $(docker ps --filter "name=v$NAME" --format '{{.Names}}' | tr '\n' ' ')"
date -u +"started %F %T UTC" > "$V/run.started"
launch_pipeline "$V"
echo "$NAME: pipeline launched; follow $V/run.log, then: make verify-compare NAME=$NAME"
