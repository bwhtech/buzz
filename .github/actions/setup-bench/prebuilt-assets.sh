#!/usr/bin/env bash
# Install an app's per-commit prebuilt assets (GitHub release `assets-<branch>`)
# into the bench, so CI can reuse them instead of rebuilding.
# usage: prebuilt-assets.sh <app> <owner/repo> <branch> [commit]
# Backwards-compatible: a single arg is treated as: frappe frappe/frappe <branch>
# Writes ok=true|false to $GITHUB_OUTPUT. Never fails the job: a miss falls back to building.
set -uo pipefail

BENCH=/home/runner/frappe-bench
if [ $# -eq 1 ]; then
    APP=frappe
    REPO=frappe/frappe
    BRANCH="${1:-develop}"
    SHA=""
elif [ $# -ge 3 ] && [ $# -le 4 ]; then
    APP="$1"
    REPO="$2"
    BRANCH="${3:-develop}"
    SHA="${4:-}"
else
    echo "usage: $0 <app> <owner/repo> <branch> [commit]" >&2
    echo "ok=false" >> "$GITHUB_OUTPUT"
    exit 0
fi

if [ -z "$SHA" ]; then
    SHA="$(git -C "$BENCH/apps/$APP" rev-parse HEAD)"
fi
NAME="${APP}-${SHA}.tar.gz"
BASE="https://github.com/${REPO}/releases/download/assets-${BRANCH//\//-}"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

fail() { echo "prebuilt $APP assets unavailable: $1"; echo "ok=false" >> "$GITHUB_OUTPUT"; exit 0; }

curl -fsSL --retry 2 --max-time 60 -o "$WORK/$NAME.sha256" "$BASE/$NAME.sha256" || fail "no archive for ${SHA:0:10}"
curl -fsSL --retry 2 --max-time 120 -o "$WORK/$NAME" "$BASE/$NAME" || fail "download failed"
(cd "$WORK" && sha256sum -c "$NAME.sha256") || fail "checksum mismatch"

mkdir "$WORK/files"
tar -xzf "$WORK/$NAME" -C "$WORK/files" || fail "bad archive"

python3 -I - "$WORK/files" "$BENCH" "$APP" "$SHA" <<'PY' || fail "install failed"
import json, shutil, sys
from pathlib import Path

files, bench, app_name, sha = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4]
manifest = json.loads((files / "manifest.json").read_text())
assert manifest["app"] == app_name and manifest["commit"] == sha, "archive is for another commit"
app = bench / "apps" / app_name
for rel in manifest["paths"]:
    assert not rel.startswith(("/", "..")) and ".." not in rel.split("/") and "\0" not in rel, rel
    assert (files / rel).exists(), rel
    target = app / rel
    if target.is_dir() and not target.is_symlink():
        shutil.rmtree(target)
    else:
        target.unlink(missing_ok=True)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(files / rel), str(target))

assets = bench / "sites" / "assets"
assets.mkdir(parents=True, exist_ok=True)
public = app / app_name / "public"
if public.is_dir():
    link = assets / app_name
    if link.is_symlink():
        link.unlink()
    if not link.exists():
        link.symlink_to(public.resolve())

prefix = f"/assets/{app_name}/"
for name in ("assets.json", "assets-rtl.json"):
    if name not in manifest:
        continue
    path = assets / name
    current = json.loads(path.read_text()) if path.exists() else {}
    current = {
        k: v for k, v in current.items() if not (isinstance(v, str) and v.startswith(prefix))
    }
    entries = manifest[name]
    assert isinstance(entries, dict), name
    # Every URL must resolve to a file the archive shipped.
    for url in entries.values():
        assert isinstance(url, str) and url.startswith(prefix), url
        rel = url.removeprefix(prefix)
        assert rel and not rel.startswith("/") and ".." not in rel.split("/") and "\0" not in rel, url
        assert (public / rel).is_file(), url
    current.update(entries)
    path.write_text(json.dumps(current, indent=4) + "\n")
PY

if [ -d "$BENCH/apps/$APP/$APP/public/dist" ]; then
    size="$(du -sh "$BENCH/apps/$APP/$APP/public/dist" | cut -f1)"
    echo "installed prebuilt $APP assets for ${SHA:0:10} ($size dist)"
else
    echo "installed prebuilt $APP assets for ${SHA:0:10}"
fi
echo "ok=true" >> "$GITHUB_OUTPUT"
