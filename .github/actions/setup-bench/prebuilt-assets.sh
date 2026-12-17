#!/usr/bin/env bash
# Install frappe's per-commit prebuilt assets (frappe/frappe release `assets-<branch>`)
# into the bench, so only the remaining apps need `bench build`.
# Writes ok=true|false to $GITHUB_OUTPUT. Never fails the job: a miss means a full build.
set -uo pipefail

BENCH=/home/runner/frappe-bench
BRANCH="${1:-develop}"
SHA="$(git -C "$BENCH/apps/frappe" rev-parse HEAD)"
NAME="frappe-${SHA}.tar.gz"
BASE="https://github.com/frappe/frappe/releases/download/assets-${BRANCH//\//-}"
WORK="$(mktemp -d)"

fail() { echo "prebuilt assets unavailable: $1"; echo "ok=false" >> "$GITHUB_OUTPUT"; exit 0; }

curl -fsSL --retry 2 --max-time 60 -o "$WORK/$NAME.sha256" "$BASE/$NAME.sha256" || fail "no archive for ${SHA:0:10}"
curl -fsSL --retry 2 --max-time 120 -o "$WORK/$NAME" "$BASE/$NAME" || fail "download failed"
(cd "$WORK" && sha256sum -c "$NAME.sha256") || fail "checksum mismatch"

mkdir "$WORK/files"
tar -xzf "$WORK/$NAME" -C "$WORK/files" || fail "bad archive"

python3 -I - "$WORK/files" "$BENCH" "$SHA" <<'PY' || fail "install failed"
import json, shutil, sys
from pathlib import Path

files, bench, sha = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
manifest = json.loads((files / "manifest.json").read_text())
assert manifest["app"] == "frappe" and manifest["commit"] == sha, "archive is for another commit"
app = bench / "apps" / "frappe"
for rel in manifest["paths"]:
    assert not rel.startswith(("/", "..")) and ".." not in rel.split("/"), rel
    assert (files / rel).exists(), rel
    target = app / rel
    shutil.rmtree(target, ignore_errors=True)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(files / rel), str(target))

assets = bench / "sites" / "assets"
assets.mkdir(parents=True, exist_ok=True)
for name in ("assets.json", "assets-rtl.json"):
    if name not in manifest:
        continue
    path = assets / name
    current = json.loads(path.read_text()) if path.exists() else {}
    current.update(manifest[name])
    path.write_text(json.dumps(current, indent=4) + "\n")
    # Every URL must resolve to a file the archive shipped.
    for url in manifest[name].values():
        rel = url.removeprefix("/assets/frappe/")
        assert (app / "frappe" / "public" / rel).is_file(), url
PY

echo "installed prebuilt frappe assets for ${SHA:0:10} ($(du -sh "$BENCH/apps/frappe/frappe/public/dist" | cut -f1))"
echo "ok=true" >> "$GITHUB_OUTPUT"
