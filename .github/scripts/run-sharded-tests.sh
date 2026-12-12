#!/usr/bin/env bash
# Runs the buzz suite as parallel workers pulling from a chunked work queue, each worker
# on its own copy of SITE. Tests mostly wait on the database, so workers overlap well on
# one runner while finer chunks eliminate tail skew. Run from the bench directory on a fresh CI runner.
#
# usage: run-sharded-tests.sh SITE SHARD_COUNT [extra run-parallel-tests options]
set -euo pipefail

SITE=$1
SHARD_COUNT=$2
shift 2
TOTAL_CHUNKS=$((SHARD_COUNT * 4))
# `root` must match MARIADB_ROOT_PASSWORD on the caller's service.
DB=(--host 127.0.0.1 -u root -proot)
SOURCE_DB=$(jq -r .db_name "sites/$SITE/site_config.json")
PASSWORD=$(jq -r .db_password "sites/$SITE/site_config.json")
USER_HOST=$(mariadb "${DB[@]}" -N -e "SELECT host FROM mysql.user WHERE user = '$SOURCE_DB' LIMIT 1")

DUMP_FILE=$(mktemp /tmp/buzz-site-XXXXXX.sql)
QUEUE_DIR=$(mktemp -d)
trap 'rm -rf "$DUMP_FILE" "$QUEUE_DIR"' EXIT
mkdir -p logs

mariadb-dump "${DB[@]}" --single-transaction --no-tablespaces "$SOURCE_DB" > "$DUMP_FILE"

clone_site() {
	local database="${SOURCE_DB}_$1"
	cp -r "sites/$SITE" "sites/${SITE}_$1"
	jq --arg name "$database" '.db_name = $name | .db_user = $name' \
		"sites/$SITE/site_config.json" > "sites/${SITE}_$1/site_config.json"
	mariadb "${DB[@]}" -e "CREATE DATABASE \`$database\`;
		CREATE USER '$database'@'$USER_HOST' IDENTIFIED BY '$PASSWORD';
		GRANT ALL ON \`$database\`.* TO '$database'@'$USER_HOST';"
	mariadb "${DB[@]}" "$database" < "$DUMP_FILE"
}

clone_pids=()
for shard in $(seq 2 "$SHARD_COUNT"); do
	clone_site "$shard" &
	clone_pids+=("$!")
done
for pid in ${clone_pids[@]+"${clone_pids[@]}"}; do
	wait "$pid"
done

reset_database() {
	local site=$1 database=$2
	rm -f "sites/$site/.test_records.jsonl"
	mariadb "${DB[@]}" -e "DROP DATABASE \`$database\`;
		CREATE DATABASE \`$database\` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
	mariadb "${DB[@]}" "$database" < "$DUMP_FILE"
}

run_worker() {
	local worker=$1
	shift
	local site=$SITE
	local database=$SOURCE_DB
	if [ "$worker" -ne 1 ]; then
		site="${SITE}_$worker"
		database="${SOURCE_DB}_$worker"
	fi

	local ran=0
	for chunk in $(seq 1 "$TOTAL_CHUNKS"); do
		mkdir "$QUEUE_DIR/chunk-$chunk" 2>/dev/null || continue
		local start=$SECONDS
		if [ "$ran" -gt 0 ]; then
			reset_database "$site" "$database"
		fi
		ran=$((ran + 1))
		local rc=0
		bench --site "$site" run-parallel-tests --app buzz --build-number "$chunk" \
			--total-builds "$TOTAL_CHUNKS" "$@" > "logs/test-chunk-$chunk.log" 2>&1 || rc=$?
		echo "$rc" > "$QUEUE_DIR/rc-$chunk"
		echo "Chunk $chunk (worker $worker / $site): $((SECONDS - start))s (rc=$rc)" > "$QUEUE_DIR/time-$chunk"
	done
}

worker_pids=()
for worker in $(seq 1 "$SHARD_COUNT"); do
	run_worker "$worker" "$@" &
	worker_pids+=("$!")
done
for pid in "${worker_pids[@]}"; do
	wait "$pid"
done

echo "=== Chunk timings ==="
for chunk in $(seq 1 "$TOTAL_CHUNKS"); do
	cat "$QUEUE_DIR/time-$chunk"
done

# run-parallel-tests exits non-zero on failure only when CI is set, as it is on GitHub runners.
failed=0
for chunk in $(seq 1 "$TOTAL_CHUNKS"); do
	rc=$(cat "$QUEUE_DIR/rc-$chunk")
	if [ "$rc" -ne 0 ]; then
		failed=1
		echo "::error::Chunk $chunk failed (exit $rc)"
	fi
	cat "logs/test-chunk-$chunk.log"
done
exit "$failed"
