#!/usr/bin/env bash
# Foreground supervisor; no boot service and no automatic restart.
set -Eeuo pipefail
set +x
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
ROOT=$PWD
PYTHON="$ROOT/.venv/bin/python"
HOST=${HOST:-192.168.88.3}
PORT=${PORT:-8792}

if (( BASH_VERSINFO[0] < 4 || (BASH_VERSINFO[0] == 4 && BASH_VERSINFO[1] < 3) )); then
    printf 'Bash 4.3+ is required.\n' >&2
    exit 1
fi
if [[ ! -x "$PYTHON" ]]; then
    printf 'Missing .venv/bin/python; install dependencies first (see README).\n' >&2
    exit 1
fi
# Never source .env as shell code or print it. The app loads it itself.
# Use one dedicated worker even if .env enables the development inline worker.
export WORKER_INLINE=false
"$PYTHON" - "$HOST" "$PORT" <<'PY'
import socket
import sys
try:
    host, raw_port = sys.argv[1:]
    if not raw_port.isascii() or not raw_port.isdecimal():
        raise ValueError()
    port = int(raw_port)
    if not 1 <= port <= 65535:
        raise ValueError()
    addresses = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    for family, kind, proto, _, address in addresses:
        with socket.socket(family, kind, proto) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(address)
except (OSError, ValueError):
    sys.exit('Cannot bind HOST/PORT: check address, port range, or an existing service.')
PY

pids=()
cleanup() {
    local status=$? pid active attempt
    trap '' INT TERM
    trap - EXIT
    # Job control gives each service its own process group, including CLI children.
    for pid in "${pids[@]}"; do kill -TERM -- "-$pid" 2>/dev/null || true; done
    # Bound shutdown even if a service/descendant ignores TERM.
    for ((attempt=0; attempt<100; attempt++)); do
        active=false
        for pid in "${pids[@]}"; do
            if kill -0 -- "-$pid" 2>/dev/null; then active=true; fi
        done
        if [[ $active == false ]]; then break; fi
        sleep 0.1
    done
    for pid in "${pids[@]}"; do kill -KILL -- "-$pid" 2>/dev/null || true; done
    for pid in "${pids[@]}"; do wait "$pid" 2>/dev/null || true; done
    exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
set -m
"$PYTHON" -m uvicorn app.main:app --host "$HOST" --port "$PORT" --timeout-graceful-shutdown 5 &
pids+=("$!")
"$PYTHON" -m app.worker &
pids+=("$!")
printf 'Web and worker launched. Ctrl+C stops both.\n'
status=0
wait -n "${pids[@]}" || status=$?
printf 'A service exited; stopping both.\n' >&2
# Even an unexpected clean service exit means the pair is no longer available.
if (( status == 0 )); then status=1; fi
exit "$status"
