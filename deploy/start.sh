#!/usr/bin/env bash
# Starts every CarbonKhata process inside the container and serves them on one port ($PORT, default 7860).
# If any process stops, the container stops, so the host (Hugging Face, Docker) restarts it cleanly.
set -euo pipefail
cd /app
PORT="${PORT:-7860}"
DATA=/home/user/data
umask 022
mkdir -p "$DATA" /tmp/nginx
# PostgreSQL's helper refuses a world-writable runtime directory.
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/tmp/runtime-$(id -u)}"
mkdir -p "$XDG_RUNTIME_DIR" && chmod 700 "$XDG_RUNTIME_DIR"

# Already running (e.g. the start command ran twice)? Then there is nothing to do.
if (echo > "/dev/tcp/127.0.0.1/${PORT}") 2>/dev/null; then echo "[start] CarbonKhata is already running on port $PORT"; exit 0; fi
# After the machine was stopped, PostgreSQL may have left a stale lock file behind.
PGD="${CARBONKHATA_DATA_DIR:-$DATA/pgdata}"
if [ -f "$PGD/postmaster.pid" ] && ! cat /proc/[0-9]*/comm 2>/dev/null | grep -qx postgres; then rm -f "$PGD/postmaster.pid"; fi

# A shared deployment needs its own secret. If none is set (e.g. as a Space secret), make one per start:
# sign-ins simply end when the container restarts.
export JWT_SECRET="${JWT_SECRET:-$(python -c 'import secrets; print(secrets.token_urlsafe(48))')}"

# Optional password for the demo tools (demo controls, device pages, dummy-API control room, WhatsApp simulator).
# Set DEMO_PASSWORD (user name: demo) as a Space secret; without it they are open to anyone with the link.
if [ -n "${DEMO_PASSWORD:-}" ]; then
  printf 'demo:{PLAIN}%s\n' "$DEMO_PASSWORD" > /tmp/nginx/htpasswd
  AUTH='auth_basic "CarbonKhata demo tools"; auth_basic_user_file /tmp/nginx/htpasswd;'
else
  AUTH=''
fi
sed -e "s|__PORT__|$PORT|" -e "s|__AUTH__|$AUTH|g" deploy/nginx.conf.template > /tmp/nginx/nginx.conf

echo "[start] database: migrations"
(cd api && python -m alembic upgrade head)
if [ ! -f "$DATA/.seeded" ]; then
  echo "[start] database: loading the fictional demo data"
  (cd api && python -m app.seed.run) && touch "$DATA/.seeded"
fi

pids=()
# Each process's output is prefixed with its name; per-request httpx lines are dropped to keep the log readable.
run() { local name=$1 dir=$2; shift 2; (cd "$dir" && "$@" 2>&1 | grep --line-buffered -v -e 'HTTP Request:' -e 'apscheduler.executors' | sed -u "s/^/[$name] /") & pids+=($!); }
wait_port() { for _ in $(seq 1 "${2:-90}"); do (echo > "/dev/tcp/127.0.0.1/$1") 2>/dev/null && return 0; sleep 1; done; echo "[start] port $1 did not open"; return 1; }

run hub /app python -m mockapis.hub.main
wait_port 9000 30 || true
run api /app/api python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log --proxy-headers
wait_port 8000 120
run sim /app/sim python -m simulator.service
run nginx /app nginx -c /tmp/nginx/nginx.conf -g 'daemon off;'
wait_port "$PORT" 20
echo "[start] CarbonKhata is up on port $PORT: product /, demo controls /controls/, dummy-API control room /_admin, WhatsApp simulator /_whatsapp"

trap 'kill "${pids[@]}" 2>/dev/null || true' TERM INT
wait -n "${pids[@]}"
echo "[start] a process stopped; shutting down so the container restarts"
kill "${pids[@]}" 2>/dev/null || true
exit 1
