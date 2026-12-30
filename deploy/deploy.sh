#!/usr/bin/env bash
# Safe deploy for Recovery Tracker. Run on the VPS as root from the repo copy, after `git pull`.
#   deploy/deploy.sh [--dry-run]
# Env overrides: CONTAINER IMAGE VOLUME PORT ENV_FILE BACKUP_DIR WAIT_SECS
set -euo pipefail

CONTAINER="${CONTAINER:-recovery-app}"
IMAGE="${IMAGE:-recovery-tracker}"
VOLUME="${VOLUME:-recovery_data}"
PORT="${PORT:-8000}"
ENV_FILE="${ENV_FILE:-/root/recovery.env}"
BACKUP_DIR="${BACKUP_DIR:-/root/backups}"
WAIT_SECS="${WAIT_SECS:-90}"
PREV_NAME="${CONTAINER}-prev"
DB_PATH_IN_VOLUME="/app/data/recovery.db"

DRY=0
case "${1:-}" in
  --dry-run) DRY=1 ;;
  "") ;;
  *) echo "usage: $0 [--dry-run]" >&2; exit 2 ;;
esac

# Print the command; run it only when not a dry run.
run() {
  if [[ $DRY -eq 1 ]]; then echo "[dry-run] $*"; else "$@"; fi
}
step() { echo; echo "== $*"; }

cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.."

SHA="$(git rev-parse --short HEAD)"
TS="$(date -u +%Y%m%d_%H%M%S)"
NEW_TAG="${IMAGE}:${SHA}"
BACKUP="${BACKUP_DIR}/recovery_pre-deploy_${TS}.db"
echo "Deploying ${NEW_TAG} as container '${CONTAINER}' (port ${PORT})"
[[ $DRY -eq 1 ]] && echo "(dry run: nothing is changed)"

if [[ $DRY -eq 0 && ! -r "$ENV_FILE" ]]; then
  echo "env file $ENV_FILE not found or unreadable (see deploy/README.md)" >&2; exit 1
fi

# --- 1. back up the database ---
step "1/5 back up the database to ${BACKUP}"
run mkdir -p "$BACKUP_DIR"
if [[ $DRY -eq 1 ]]; then
  echo "[dry-run] sqlite3 <volume>/recovery.db \".backup '${BACKUP}'\"   (or docker cp when sqlite3 is missing)"
else
  if command -v sqlite3 >/dev/null 2>&1; then
    MOUNT="$(docker volume inspect -f '{{ .Mountpoint }}' "$VOLUME")"
    sqlite3 "${MOUNT}/recovery.db" ".backup '${BACKUP}'"
  else
    docker cp "${CONTAINER}:${DB_PATH_IN_VOLUME}" "$BACKUP"
  fi
  if [[ ! -s "$BACKUP" ]]; then
    echo "backup is missing or empty: ${BACKUP}. Aborting, nothing changed." >&2; exit 1
  fi
  echo "backup ok: $(du -h "$BACKUP" | cut -f1)"
fi

# --- 2. build the new image, remember the running one ---
step "2/5 build ${NEW_TAG}"
PREV_IMAGE=""
if [[ $DRY -eq 0 ]] && docker inspect "$CONTAINER" >/dev/null 2>&1; then
  PREV_IMAGE="$(docker inspect -f '{{ .Image }}' "$CONTAINER")"
  echo "previous image: ${PREV_IMAGE}"
fi
run docker build -t "$NEW_TAG" .

# --- 3. swap containers ---
step "3/5 stop old container, start new one"
HAD_OLD=0
if [[ $DRY -eq 1 ]] || docker inspect "$CONTAINER" >/dev/null 2>&1; then
  HAD_OLD=1
  run docker rm -f "$PREV_NAME" 2>/dev/null || true
  run docker stop "$CONTAINER"
  run docker rename "$CONTAINER" "$PREV_NAME"
fi
# a failed `docker run` (bad env file, say) must still reach the rollback below, not exit under set -e
started=1
# DATABASE_URL is forced (a later -e wins over the env file): a missing or wrong value would
# start the app on an empty db outside the volume, with the default logins
run docker run -d --name "$CONTAINER" --restart unless-stopped --network host \
  -v "${VOLUME}:/app/data" --env-file "$ENV_FILE" \
  -e "DATABASE_URL=sqlite:///${DB_PATH_IN_VOLUME}" "$NEW_TAG" || started=0

# --- 4. wait for health ---
step "4/5 wait up to ${WAIT_SECS}s for http://127.0.0.1:${PORT}/api/health"
healthy=0
if [[ $started -eq 0 ]]; then
  echo "the new container did not start"
elif [[ $DRY -eq 1 ]]; then
  echo "[dry-run] poll the health URL every 2s until HTTP 200"
  healthy=1
else
  deadline=$(( $(date +%s) + WAIT_SECS ))
  while [[ $(date +%s) -lt $deadline ]]; do
    code="$(curl -s -o /dev/null -m 5 -w '%{http_code}' "http://127.0.0.1:${PORT}/api/health" || true)"
    if [[ "$code" == "200" ]]; then healthy=1; break; fi
    sleep 2
  done
  # the 200 must come from the new container, on the real data
  if [[ $healthy -eq 1 ]]; then
    sleep 3
    state="$(docker inspect -f '{{ .State.Running }} {{ .RestartCount }}' "$CONTAINER" 2>/dev/null || echo "missing")"
    if [[ "$state" != "true 0" ]]; then
      echo "the new container is not running cleanly (running/restarts: ${state})"; healthy=0
    fi
  fi
  if [[ $healthy -eq 1 ]]; then
    count_sql="select count(*) from customers"
    new_count="$(docker exec "$CONTAINER" python -c "import sqlite3;print(sqlite3.connect('${DB_PATH_IN_VOLUME}').execute('${count_sql}').fetchone()[0])" 2>/dev/null || echo "?")"
    old_count="?"
    command -v sqlite3 >/dev/null 2>&1 && old_count="$(sqlite3 "$BACKUP" "$count_sql" 2>/dev/null || echo "?")"
    echo "customers: ${new_count} now, ${old_count} in the backup"
    if ! [[ "$new_count" =~ ^[0-9]+$ ]] || [[ "$new_count" -eq 0 && "$old_count" != "0" ]] \
       || { [[ "$old_count" =~ ^[0-9]+$ ]] && [[ "$new_count" -lt "$old_count" ]]; }; then
      echo "the new container does not see the real database"; healthy=0
    fi
  fi
fi

# --- 5. keep or roll back ---
if [[ $healthy -eq 1 ]]; then
  step "5/5 healthy: removing the previous container"
  [[ $HAD_OLD -eq 1 ]] && run docker rm -f "$PREV_NAME"
  if [[ $DRY -eq 1 ]]; then echo "(dry run finished)"; else echo "Deployed ${SHA} (${NEW_TAG}). Backup: ${BACKUP}"; fi
  exit 0
fi

step "5/5 UNHEALTHY: rolling back"
echo "--- last 50 log lines of the new container ---"
docker logs --tail 50 "$CONTAINER" 2>&1 || true
docker rm -f "$CONTAINER" >/dev/null 2>&1 || true
if [[ $HAD_OLD -eq 1 ]]; then
  docker rename "$PREV_NAME" "$CONTAINER"
  docker update --restart unless-stopped "$CONTAINER" >/dev/null 2>&1 || true
  docker start "$CONTAINER"
  echo "previous container is running again (image ${PREV_IMAGE:-unknown})"
else
  echo "there was no previous container to restore"
fi
echo "Deploy of ${SHA} FAILED and was rolled back. DB backup: ${BACKUP}" >&2
exit 1
