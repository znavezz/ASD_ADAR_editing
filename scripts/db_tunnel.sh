#!/usr/bin/env bash
# db_tunnel.sh - reach the database stack from any host that is not ASD_DB_HOST.
#
#   scripts/db_tunnel.sh [--env-file .env]
#
# Forwards the four stack ports (prod Hasura and Postgres, test Hasura and Postgres)
# from this machine's 127.0.0.1 to the same ports on ASD_DB_HOST, so `.env`, the
# oracle, the figures and export_tables.py work unchanged. Read-only work is fine
# through the tunnel; anything that writes (run_pipeline.py, reset_db.sh) must run on
# ASD_DB_HOST itself, because it uses `docker exec`. Idempotent: does nothing if the
# tunnel is already up. Why this exists: docs/decisions/0006.
set -euo pipefail
cd "$(dirname "$0")/.."
ENV_FILE=.env
[[ "${1:-}" == "--env-file" ]] && ENV_FILE="$2"
set -a; source "$ENV_FILE"; set +a
: "${ASD_DB_HOST:?set ASD_DB_HOST in $ENV_FILE}"

if [[ "$(hostname -s)" == "$ASD_DB_HOST" ]]; then
  echo "This is $ASD_DB_HOST; the stack is local, no tunnel needed."; exit 0
fi
if curl -s -o /dev/null --max-time 3 "http://127.0.0.1:${GRAPHQL_PORT}/healthz"; then
  echo "Port ${GRAPHQL_PORT} already answers; tunnel (or a local stack) is up."; exit 0
fi
ports=(8789 5435 8793 5439)
args=()
for p in "${ports[@]}"; do args+=(-L "127.0.0.1:$p:127.0.0.1:$p"); done
ssh -f -N -o BatchMode=yes -o ExitOnForwardFailure=yes \
    -o ServerAliveInterval=30 -o ServerAliveCountMax=3 "${args[@]}" "$ASD_DB_HOST"
echo "Tunnel to $ASD_DB_HOST up: ports ${ports[*]} on 127.0.0.1."
