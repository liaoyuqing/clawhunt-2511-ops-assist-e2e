#!/usr/bin/env bash
# One command: bring the full stack up with docker compose, run the whole E2E
# suite against it, collect the evidence the order asks for, tear down.
#
#   bash scripts/e2e-stack.sh
#
# Evidence is written under docs/checks/compose/:
#   containers.txt            six services, each a separate container (service, name, id, image, state, health)
#   postgres-version.txt      server banner read inside the postgres container
#   redis-version.txt         Redis server version read inside the redis container
#   egress-summary.txt        outbound requests recorded per container, with request counts
#   pytest-e2e-compose.log    full pytest output against the live stack
#   run-summary.txt           exit code, run id, commit, docker version, version lines
#
# Everything is read from the environment; this script writes no credential.
set -euo pipefail

cd "$(dirname "$0")/.."
OUT=docs/checks/compose
mkdir -p "$OUT" data
rm -f data/*.jsonl data/ops_egress_block.log 2>/dev/null || true

DOCKER_VERSION=$(docker version --format '{{.Server.Version}}' 2>/dev/null || echo unknown)
COMMIT=$(git rev-parse HEAD 2>/dev/null || echo unknown)
WORKFLOW_RUN_ID=${GITHUB_RUN_ID:-local}
WORKFLOW_RUN_URL=${GITHUB_SERVER_URL:-https://github.com}/${GITHUB_REPOSITORY:-unknown}/actions/runs/${GITHUB_RUN_ID:-0}

echo "[1/6] docker compose up -d --build"
docker compose up -d --build

echo "[2/6] waiting for all six services to become healthy"
for svc in postgres redis mock-vendor gateway review-queue ops-assist; do
  ok=0
  for _ in $(seq 1 90); do
    health=$(docker compose ps --format '{{.Health}}' "$svc" 2>/dev/null | head -n1)
    state=$(docker compose ps --format '{{.State}}' "$svc" 2>/dev/null | head -n1)
    if [ "$health" = "healthy" ] || { [ "$state" = "running" ] && [ -z "$health" ]; }; then ok=1; break; fi
    sleep 2
  done
  if [ "$ok" -ne 1 ]; then
    echo "service $svc did not become healthy" >&2
    docker compose ps -a >> "$OUT/failure-containers.txt" 2>&1 || true
    docker compose logs --no-color >> "$OUT/failure-logs.txt" 2>&1 || true
    exit 1
  fi
done

echo "[3/6] asserting six running containers and recording versions"
docker compose ps -a --format '{{.Service}}|{{.Name}}|{{.ID}}|{{.Image}}|{{.State}}|{{.Health}}' | sort > "$OUT/containers.txt"
count=$(grep -c '|' "$OUT/containers.txt" 2>/dev/null || true); [ -z "$count" ] && count=0
running=$(grep -c '|running|' "$OUT/containers.txt" 2>/dev/null || true); [ -z "$running" ] && running=0
if [ "$count" -ne 6 ] || [ "$running" -ne 6 ]; then
  echo "expected exactly 6 running services, got count=$count running=$running" >&2
  { echo "expected 6 running services, got count=$count running=$running"; cat "$OUT/containers.txt"; } >> "$OUT/failure-containers.txt" 2>&1 || true
  docker compose logs --no-color >> "$OUT/failure-logs.txt" 2>&1 || true
  exit 1
fi
docker compose exec -T postgres psql -U "${POSTGRES_USER:-ops}" -d "${POSTGRES_DB:-ops}" -tAc "select version()" | tee "$OUT/postgres-version.txt"
docker compose exec -T redis redis-server --version | tee "$OUT/redis-version.txt"

echo "[4/6] running the E2E suite against the live stack"
export COMPOSE_MODE=1
export OPS_BASE_URL=http://127.0.0.1:8080
export COMPOSE_DATA_DIR="$(pwd)/data"
export COMPOSE_GATEWAY_URL=http://gateway:8100
export COMPOSE_QUEUE_URL=http://review-queue:8102
export DATABASE_URL="postgresql+psycopg://${POSTGRES_USER:-ops}:${POSTGRES_PASSWORD:-ops}@127.0.0.1:5432/${POSTGRES_DB:-ops}"
export REDIS_URL="redis://127.0.0.1:6379/0"
set +e
python -m pytest tests/e2e -v -s 2>&1 | tee "$OUT/pytest-e2e-compose.log"
code=${PIPESTATUS[0]}
set -e

echo "[5/6] outbound-request summary per container"
read_log() {
  local svc="$1" path="$2" label="$3"
  local tmp; tmp=$(mktemp)
  docker compose exec -T "$svc" sh -lc "test -f $path && cat $path || true" > "$tmp" 2>/dev/null || true
  local n; n=$(grep -c . "$tmp" 2>/dev/null || true); [ -z "$n" ] && n=0
  echo "== $label ($path) =="
  echo "requests=$n"
  sed 's/^/  /' "$tmp"
  echo
  rm -f "$tmp"
}
{
  echo "outbound request summary — per-container records (mounted from ./data)"
  read_log ops-assist /data/ops_egress_access.jsonl "ops-assist egress access log"
  read_log ops-assist /data/ops_egress_block.log "ops-assist egress BLOCK log (must be empty)"
  read_log gateway /data/gateway_egress.jsonl "gateway egress log (gateway forwards to the model vendor; ops-assist never calls the vendor)"
  read_log mock-vendor /data/mock_vendor_requests.jsonl "mock vendor received requests"
} > "$OUT/egress-summary.txt"

echo "[6/6] writing run summary and tearing down"
{
  echo "pytest exit=${code}"
  echo "workflow_run_id=${WORKFLOW_RUN_ID}"
  echo "workflow_run_url=${WORKFLOW_RUN_URL}"
  echo "commit=${COMMIT}"
  echo "docker_version=${DOCKER_VERSION}"
  cat "$OUT/postgres-version.txt"
  cat "$OUT/redis-version.txt"
  tail -n 1 "$OUT/pytest-e2e-compose.log"
} > "$OUT/run-summary.txt"

docker compose down -v
cat "$OUT/run-summary.txt"
exit "$code"
