#!/usr/bin/env bash
# Sanity check after Setup Bench: the site opens, and (with assets) every asset resolves.
set -euo pipefail
SITE="$1"; BUILD_ASSETS="$2"
cd /home/runner/frappe-bench

bench --site "$SITE" list-apps
bench --site "$SITE" execute frappe.db.get_single_value --args '["System Settings", "country"]' > /dev/null
bench --site "$SITE" execute frappe.get_installed_apps
jq -c '{allow_tests, host_name}' "sites/$SITE/site_config.json"

# The base-site SQL (restored or freshly dumped) must load into an empty database.
if [ -f /tmp/base-site.sql.gz ]; then
  DB=(--host 127.0.0.1 --port 3306 -u root -proot)
  mariadb "${DB[@]}" -e "DROP DATABASE IF EXISTS cibench_rt; CREATE DATABASE cibench_rt"
  gzip -dc /tmp/base-site.sql.gz | mariadb "${DB[@]}" cibench_rt
  echo "roundtrip tables: $(mariadb "${DB[@]}" -N -e 'SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = "cibench_rt"')"
  echo "sql header: $(gzip -dc /tmp/base-site.sql.gz | head -2 | tr '\n' ' ' | cut -c1-120)"
fi

[ "$BUILD_ASSETS" == "true" ] || exit 0

python3 -I - <<'PY'
import json
from pathlib import Path
root = Path("sites/assets")
missing = []
for name in ("assets.json", "assets-rtl.json"):
    entries = json.loads((root / name).read_text())
    for url in entries.values():
        rel = url.removeprefix("/assets/")
        if not (root / rel).is_file():
            missing.append(url)
    print(f"{name}: {len(entries)} entries, {len([u for u in entries.values() if '/assets/buzz/' in u])} buzz")
assert not missing, missing[:5]
PY
sha256sum sites/assets/assets.json sites/assets/assets-rtl.json
for f in assets assets-rtl; do echo "canonical $f $(jq -S -c . sites/assets/$f.json | sha256sum | cut -c1-16)"; done

bench --site "$SITE" serve --port 8000 --noreload > "${RUNNER_TEMP}/serve.log" 2>&1 &
SERVER=$!
for _ in $(seq 1 30); do curl -sf "http://$SITE:8000/login" -o "${RUNNER_TEMP}/login.html" && break; sleep 1; done
URLS=$(grep -o '/assets/[^"'"'"' )]*\.\(js\|css\)' "${RUNNER_TEMP}/login.html" | sort -u)
DESK=$(jq -r '."desk.bundle.js"' sites/assets/assets.json)
for u in $URLS $DESK; do
  code=$(curl -s -o /dev/null -w '%{http_code}' "http://$SITE:8000$u")
  echo "$code $u"
  [ "$code" == "200" ]
done
kill $SERVER || true
