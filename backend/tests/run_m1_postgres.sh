#!/usr/bin/env bash
# Disposable PostgreSQL integration suite. Run from any directory after uv sync --locked.
set -euo pipefail

root=$(cd "$(dirname "$0")/../.." && pwd)
scratch=$(mktemp -d)
containers=()
cleanup() {
  for container in "${containers[@]}"; do
    docker rm -f "$container" >/dev/null || true
  done
  rm -rf -- "$scratch"
}
trap cleanup EXIT

export DESK_M1_TEST_ADMIN=synthetic-admin DESK_M1_TEST_RUNTIME=synthetic-runtime
export DESK_M1_TEST_MIGRATOR=synthetic-migrator
export DESK_DB_HOST=127.0.0.1 DESK_DB_NAME=service_desk_test DESK_DB_USER=desk_migrator
export DESK_DB_PASSWORD="$DESK_M1_TEST_MIGRATOR"
mkdir "$scratch/secrets"
printf '%s\n' "$DESK_M1_TEST_RUNTIME" > "$scratch/secrets/desk_runtime_password"
printf '%s\n' "$DESK_M1_TEST_MIGRATOR" > "$scratch/secrets/desk_migration_password"
# The container's postgres user reads synthetic credentials from this mount.
chmod 755 "$scratch/secrets"
chmod 644 "$scratch/secrets/"*
cd "$root/backend"

for path in fresh baseline; do
  container=$(docker run -d --tmpfs /var/lib/postgresql/data -p 127.0.0.1::5432 \
    -e POSTGRES_DB=service_desk_test -e POSTGRES_PASSWORD="$DESK_M1_TEST_ADMIN" \
    -v "$scratch/secrets:/run/secrets:ro" \
    -v "$root/infrastructure/postgres/10-init.sh:/docker-entrypoint-initdb.d/10-init.sh:ro" \
    -v "$root/infrastructure/postgres/20-audit-maintenance.sql:/docker-entrypoint-initdb.d/20-audit-maintenance.sql:ro" \
    postgres:17.12-alpine)
  containers+=("$container")
  for ((attempt=0; attempt<60; attempt++)); do
    if docker exec "$container" pg_isready -h 127.0.0.1 -U postgres -d service_desk_test >/dev/null; then
      break
    fi
    sleep 1
  done
  if ((attempt == 60)); then
    printf 'Isolated PostgreSQL did not become ready.\n' >&2
    exit 1
  fi
  published=$(docker port "$container" 5432/tcp)
  export DESK_DB_PORT="${published##*:}" DESK_M1_TEST_PORT="${published##*:}"

  if [[ "$path" == baseline ]]; then
    uv run --locked alembic upgrade 0001_foundation
    uv run --locked alembic upgrade 0007_service_catalog
    docker exec -i "$container" psql -X -U postgres -d service_desk_test -v ON_ERROR_STOP=1 <<'SQL'
BEGIN;
INSERT INTO desk.users (id, email, display_name, password_hash, disabled_at)
VALUES ('00000000-0000-0000-0000-000000000001', 'legacy@example.invalid',
        'Disabled Migration Fixture', '$argon2id$synthetic-disabled', now());
INSERT INTO desk.support_queues (id, code, name, tier)
VALUES ('00000000-0000-0000-0000-000000000002', 'legacy-l1', 'Migration Queue', 1);
INSERT INTO desk.tickets (id, requester_id, queue_id, summary, description)
VALUES ('00000000-0000-0000-0000-000000000003', '00000000-0000-0000-0000-000000000001',
        '00000000-0000-0000-0000-000000000002', 'Existing ticket', 'Migration fixture');
INSERT INTO desk.incident_details (ticket_id, status, impact, urgency, priority, triaged_at)
VALUES ('00000000-0000-0000-0000-000000000003', 'triaged', 'low', 'high', 3, now());
COMMIT;
SQL
  fi
  uv run --locked alembic upgrade head
  uv run --locked alembic check
  if [[ "$path" == fresh ]]; then
    uv run --locked alembic downgrade 0001_foundation
    uv run --locked alembic upgrade head
  else
    legacy=$(docker exec "$container" psql -XAt -U postgres -d service_desk_test \
      -v ON_ERROR_STOP=1 -c "SELECT status, priority, assigned_to IS NULL, resolved_at IS NULL
      FROM desk.incident_details WHERE ticket_id='00000000-0000-0000-0000-000000000003'")
    [[ "$legacy" == 'triaged|3|t|t' ]]
    docker exec -i "$container" psql -X -U postgres -d service_desk_test -v ON_ERROR_STOP=1 <<'SQL'
BEGIN;
DELETE FROM desk.incident_details WHERE ticket_id='00000000-0000-0000-0000-000000000003';
DELETE FROM desk.tickets WHERE id='00000000-0000-0000-0000-000000000003';
DELETE FROM desk.support_queues WHERE id='00000000-0000-0000-0000-000000000002';
DELETE FROM desk.users WHERE id='00000000-0000-0000-0000-000000000001';
COMMIT;
SQL
  fi

  uv run --locked python -c 'import json; from app.seed import PERSONAS; print(json.dumps(
      {name: f"Synthetic password for {name}" for name, _, _ in PERSONAS}))' > "$scratch/passwords.json"
  if uv run --locked python -m app.seed --development < "$scratch/passwords.json"; then
    printf 'Seeder accepted an unmarked database.\n' >&2
    exit 1
  fi

  docker exec "$container" psql -X -U postgres -d service_desk_test -v ON_ERROR_STOP=1 \
    -c "COMMENT ON DATABASE service_desk_test IS 'service-desk-development-seed'"
  uv run --locked python -m app.seed --development < "$scratch/passwords.json"
  env -u DESK_DB_HOST -u DESK_DB_NAME -u DESK_DB_USER -u DESK_DB_PASSWORD -u DESK_DB_PORT \
    uv run --locked pytest
  if uv run --locked alembic downgrade 0001_foundation > "$scratch/downgrade.log" 2>&1; then
    printf 'Downgrade accepted a populated database.\n' >&2
    exit 1
  fi
  grep -Fq 'Incident assignment history requires a forward migration' "$scratch/downgrade.log"
done
