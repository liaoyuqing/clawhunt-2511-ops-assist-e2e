#!/usr/bin/env bash
# One command: bring the full stack up with docker compose, run the whole E2E
# suite against it, collect the evidence the order asks for, tear down.
#
#   bash scripts/e2e-stack.sh
#
# Evidence is written under docs/checks/compose/:
#   containers.txt            each service is a separate container (service, name, id, image, state)
#   postgres-version.txt      server banner read inside the postgres container
#   redis-version.txt         Redis server version read inside the redis container
#   egress-summary.txt        outbound requests recorded per container
#   pytest-e2e-compose.log    full pytest output against the live stack
#   run-summary.txt           exit code plus the version lines
#
# Everything is read from the environment; this script writes no credential.
set -euo pipefail

cd "$(dirname "$0")/.."
OUT=docs/checks/compose
mkdir -p "$OUT"

echo "[1/5] docker compose up -d --build"
docker compose up -d --build

echo "[2/5] waiting for healthchecks"
for svc in postgres redis; do
  for _ in $(seq 1 60); do
    state=$(docker compose ps --format "{{.Health}}" "$svc" | head -n1)
    [ "$state" = "healthy" ] && break
    sleep 2
  done
done

echo "[3/5] recording container inventory and versions"
docker compose ps --format '{{.Service}}|{{.Name}}|{{.ID}}|{{.Image}}|{{.State}}' | sort > "$OUT/containers.txt"
docker compose exec -T postgres psql -U "${POSTGRES_USER:-ops}" -d "${POSTGRES_DB:-ops}" -tAc "select version()" > "$OUT/postgres-version.txt"
docker compose exec -T redis redis-server --version > "$OUT/redis-version.txt"

echo "[4/5] running the E2E suite against the stack"
export DATABASE_URL="postgresql+psycopg://${POSTGRES_USER:-ops}:${POSTGRES_PASSWORD:-ops}@127.0.0.1:5432/${POSTGRES_DB:-ops}"
export REDIS_URL="redis://127.0.0.1:6379/0"
export GATEWAY_BASE_URL="http://127.0.0.1:${GATEWAY_PORT:-8100}"
export REVIEW_QUEUE_BASE_URL="http://127.0.0.1:${REVIEW_QUEUE_PORT:-8102}"
set +e
python -m pytest tests/e2e -v -s 2>&1 | tee "$OUT/pytest-e2e-compose.log"
code=${PIPESTATUS[0]}
set -e

echo "[5/5] outbound-request summary and teardown"
{
  echo "ops-assist egress access log"
  docker compose exec -T ops-assist cat /data/ops_egress_access.jsonl 2>/dev/null || echo "(empty)"
  echo "ops-assist egress block log"
  docker compose exec -T ops-assist cat /data/ops_egress_block.log 2>/dev/null || echo "(empty)"
  echo "gateway egress log"
  docker compose exec -T gateway cat /data/gateway_egress.jsonl 2>/dev/null || echo "(empty)"
} > "$OUT/egress-summary.txt"

{
  echo "pytest exit=${code}"
  cat "$OUT/postgres-version.txt"
  cat "$OUT/redis-version.txt"
  tail -n 1 "$OUT/pytest-e2e-compose.log"
} > "$OUT/run-summary.txt"

docker compose down -v
cat "$OUT/run-summary.txt"
exit "$code"
