#!/usr/bin/env bash
# Start, stop, or restart a production-mode Gunicorn server for Buzz API benchmarking.
#
# Usage:
#   perf/run_server.sh start
#   perf/run_server.sh stop
#   perf/run_server.sh restart
#   perf/run_server.sh status
#
# Environment overrides:
#   BENCH_DIR   Path to bench (default: $HOME/pilot/benches/dev-buzz)
#   SITE_NAME   Frappe site name (default: dev-buzz.localhost)
#   BIND        Gunicorn bind address (default: 127.0.0.1:8000)
#   WORKERS     Gunicorn workers (default: 4)
#   THREADS     Gunicorn threads per worker (default: 4)
#   PID_FILE    Gunicorn pidfile (default: /tmp/buzz-perf-gunicorn.pid)
#   LOG_FILE    Gunicorn error log (default: /tmp/buzz-perf-gunicorn.log)
set -euo pipefail

BENCH_DIR="${BENCH_DIR:-$HOME/pilot/benches/dev-buzz}"
SITE_NAME="${SITE_NAME:-dev-buzz.localhost}"
BIND="${BIND:-127.0.0.1:8000}"
WORKERS="${WORKERS:-4}"
THREADS="${THREADS:-4}"
PID_FILE="${PID_FILE:-/tmp/buzz-perf-gunicorn.pid}"
LOG_FILE="${LOG_FILE:-/tmp/buzz-perf-gunicorn.log}"
GUNICORN="$BENCH_DIR/env/bin/gunicorn"
ACTION="${1:-status}"

ensure_redis() {
	if [ -f "$BENCH_DIR/config/redis_cache.conf" ] && ! redis-cli -p 13000 ping >/dev/null 2>&1; then
		redis-server "$BENCH_DIR/config/redis_cache.conf" --daemonize yes \
			--pidfile /tmp/buzz-redis-cache.pid --logfile /tmp/buzz-redis-cache.log
	fi
	if [ -f "$BENCH_DIR/config/redis_queue.conf" ] && ! redis-cli -p 11000 ping >/dev/null 2>&1; then
		redis-server "$BENCH_DIR/config/redis_queue.conf" --daemonize yes \
			--pidfile /tmp/buzz-redis-queue.pid --logfile /tmp/buzz-redis-queue.log
	fi
}

is_running() {
	[ -f "$PID_FILE" ] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null
}

stop_server() {
	if is_running; then
		local pid
		pid="$(cat "$PID_FILE")"
		kill "$pid" 2>/dev/null || true
		for _ in $(seq 1 40); do
			kill -0 "$pid" 2>/dev/null || break
			sleep 0.25
		done
		kill -9 "$pid" 2>/dev/null || true
	fi
	rm -f "$PID_FILE"
}

start_server() {
	if is_running; then
		echo "Gunicorn already running (pid $(cat "$PID_FILE"))"
		return 0
	fi
	ensure_redis
	local host_port="$BIND"
	# Flush only stale rate-limit counters before a fresh server start so sequential runs don't collide.
	if redis-cli -p 13000 ping >/dev/null 2>&1; then
		redis-cli -p 13000 --scan --pattern '*rl:*' | xargs -r redis-cli -p 13000 DEL >/dev/null 2>&1 || true
	fi
	(
		cd "$BENCH_DIR/sites"
		export FRAPPE_SITE="$SITE_NAME"
		export PYTHONUNBUFFERED=1
		exec "$GUNICORN" \
			--bind "$BIND" \
			--workers "$WORKERS" \
			--threads "$THREADS" \
			--worker-class gthread \
			--preload \
			--timeout 120 \
			--pid "$PID_FILE" \
			--error-logfile "$LOG_FILE" \
			--log-level warning \
			--daemon \
			frappe.app:application
	)
	for _ in $(seq 1 60); do
		if curl -sf -H "Host: $SITE_NAME" "http://$host_port/api/method/ping" >/dev/null 2>&1; then
			echo "Gunicorn ready on http://$host_port (site=$SITE_NAME, workers=$WORKERS, threads=$THREADS, pid=$(cat "$PID_FILE"))"
			return 0
		fi
		sleep 0.25
	done
	echo "Gunicorn failed to start. Tail of $LOG_FILE:" >&2
	tail -n 40 "$LOG_FILE" >&2 || true
	exit 1
}

case "$ACTION" in
	start) start_server ;;
	stop) stop_server; echo "Gunicorn stopped" ;;
	restart) stop_server; start_server ;;
	status)
		if is_running; then
			echo "Gunicorn running (pid $(cat "$PID_FILE"))"
		else
			echo "Gunicorn not running"
			exit 1
		fi
		;;
	*)
		echo "Usage: $0 {start|stop|restart|status}" >&2
		exit 2
		;;
esac
