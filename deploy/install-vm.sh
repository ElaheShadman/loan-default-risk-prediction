#!/usr/bin/env bash
# Update the existing EAB deployment on Debian Trixie using a trusted bundle.
set -Eeuo pipefail
if ! [ -v WHEELHOUSE ]; then WHEELHOUSE=""; fi
SMOKE_BASE_URL=${SMOKE_BASE_URL:-}

if [ "$#" -ne 2 ] || [ "$EUID" -ne 0 ]; then
  echo "Usage: sudo bash install-vm.sh /tmp/eab-credit-COMMIT.tar.gz SHA256" >&2
  exit 2
fi
if [[ "$SMOKE_BASE_URL" != http://* && "$SMOKE_BASE_URL" != https://* ]]; then
  echo "Set SMOKE_BASE_URL to this app's existing nginx origin before deployment." >&2
  exit 2
fi
umask 022
bundle=$(realpath "$1")
expected_sha=$2
if ! [[ "$expected_sha" =~ ^[a-fA-F0-9]{64}$ ]]; then
  echo "Expected SHA256 must contain 64 hex characters." >&2
  exit 2
fi
printf '%s  %s\n' "$expected_sha" "$bundle" | sha256sum -c -
. /etc/os-release
if [ "$VERSION_CODENAME" != trixie ] || [ "$(uname -m)" != x86_64 ]; then
  echo "This pinned release targets Debian Trixie x86_64; verify another platform separately." >&2
  exit 2
fi
# nginx belongs to the VM administrator. Never install it, write its files,
# change site links, or reload/restart it, including on rollback.
if ! command -v nginx >/dev/null 2>&1; then
  echo "An existing nginx installation is required; this installer will not install or configure it." >&2
  exit 2
fi
nginx -t
if ! command -v python3 >/dev/null 2>&1; then
  echo "The existing deployment must provide Python 3.13; no system packages will be installed." >&2
  exit 2
fi
python3 -c 'import sys; assert sys.version_info[:2] == (3,13), "Expected Python 3.13 on Trixie"'

install_root=/opt/eab-credit
if [ ! -L "$install_root/current" ] || [ ! -d "$install_root/current" ]; then
  echo "Expected an existing EAB release at /opt/eab-credit/current; no fresh installation will be attempted." >&2
  exit 2
fi
if ! systemctl is-active --quiet eab-credit; then
  echo "The existing eab-credit service must be running before this update." >&2
  exit 2
fi
existing_workdir=$(systemctl show eab-credit --property=WorkingDirectory --value)
existing_command=$(systemctl show eab-credit --property=ExecStart --value)
if [ "$existing_workdir" != "$install_root/current/flask_app" ] || [[ "$existing_command" != *"$install_root/current/.venv/bin/gunicorn"* ]]; then
  echo "Existing service uses a different layout; inspect it before updating. Its configuration will not be replaced." >&2
  exit 2
fi
old_release=$(readlink -f "$install_root/current")
python3 - "$SMOKE_BASE_URL" <<'PY'
import json, sys
from urllib.request import urlopen
with urlopen(sys.argv[1].rstrip('/') + '/api/health', timeout=10) as response:
    if response.status != 200 or json.load(response) != {'status': 'ok'}:
        raise SystemExit('The existing live app did not pass its health check')
PY
# Both the new environment and pip temporary files use this disk filesystem.
# /tmp may be a small RAM-backed mount, so it is not used for package staging.
available_disk_kib=$(df -Pk "$install_root" | awk 'NR==2 {print $4}')
if [ "$available_disk_kib" -lt 750000 ]; then
  echo "Insufficient free disk space at $install_root (need 750000 KiB). The live release is unchanged." >&2
  exit 2
fi
install -d -m 0755 "$install_root/releases" "$install_root/verification"
stage=$(mktemp -d "$install_root/releases/.staging-XXXXXX")
python3 - "$bundle" "$stage" <<'PY'
import hashlib, json, pathlib, re, sys, tarfile
bundle, destination = sys.argv[1:]
with tarfile.open(bundle) as archive:
    for member in archive.getmembers():
        path = pathlib.PurePosixPath(member.name)
        if path.is_absolute() or ".." in path.parts or not (member.isfile() or member.isdir()):
            raise SystemExit("Unsafe archive member: " + member.name)
    archive.extractall(destination, filter="data")
root = pathlib.Path(destination)
manifest = json.loads((root / "deployment-manifest.json").read_text())
if not re.fullmatch(r"[a-f0-9]{40}", manifest["source_commit"]):
    raise SystemExit("Invalid source commit")
if manifest["working_tree_dirty"]:
    raise SystemExit("Preview/dirty bundle: commit and package the deployment source first")
for name, digest in manifest["files"].items():
    path = pathlib.PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts:
        raise SystemExit("Unsafe manifest path")
    actual = hashlib.sha256((root / name).read_bytes()).hexdigest()
    if actual != digest:
        raise SystemExit("File integrity mismatch: " + name)
PY

release_id=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["source_commit"][:12]+"-"+sys.argv[2][:8])' "$stage/deployment-manifest.json" "$expected_sha")
release_dir="$install_root/releases/$release_id"
if [ -e "$release_dir" ]; then
  echo "Release already exists: $release_dir. Use the recorded restart/rollback commands." >&2
  exit 2
fi
mv "$stage" "$release_dir"
chmod 0755 "$release_dir"
# Existing nginx sites may still point to current/frontend-dist.
# Keep that path available when preserving a previously configured TLS site.
ln -s flask_app/frontend/dist "$release_dir/frontend-dist"
log_dir="$install_root/verification/$release_id"
install -d -m 0755 "$log_dir"
exec > >(tee -a "$log_dir/install.log") 2>&1
echo "Release: $release_id"
cp "$release_dir/deployment-manifest.json" "$log_dir/manifest.json"
cp /etc/os-release "$log_dir/os-release"
uname -a > "$log_dir/uname.txt"
free -m > "$log_dir/memory-before.txt"

printf '%s\n' "$old_release" > "$log_dir/previous-release.txt"
systemctl cat eab-credit > "$log_dir/existing-service.txt"
activated=0

set_current() {
  local target=$1
  local link
  link=$(mktemp -u "$install_root/.current-XXXXXX")
  ln -s "$target" "$link"
  mv -Tf "$link" "$install_root/current"
}

on_failure() {
  local status=$1
  trap - ERR
  set +e
  if [ "$activated" -eq 1 ]; then
    systemctl stop eab-credit
    set_current "$old_release"
    systemctl restart eab-credit
  fi
  echo "Installation failed; previous activation restored where present. Evidence: $log_dir" >&2
  exit "$status"
}
trap 'on_failure "$?"' ERR

pip_tmp="$release_dir/.pip-tmp"
install -d -m 0700 "$pip_tmp"
TMPDIR="$pip_tmp" python3 -m venv "$release_dir/.venv"
if [ -n "$WHEELHOUSE" ]; then
  TMPDIR="$pip_tmp" "$release_dir/.venv/bin/python" -m pip install --no-cache-dir --no-index --find-links "$WHEELHOUSE" --only-binary=:all: -r "$release_dir/deploy/requirements.txt"
else
  TMPDIR="$pip_tmp" "$release_dir/.venv/bin/python" -m pip install --no-cache-dir --only-binary=:all: -r "$release_dir/deploy/requirements.txt"
fi
"$release_dir/.venv/bin/python" -m pip check
"$release_dir/.venv/bin/python" -m pip freeze > "$log_dir/pip-freeze.txt"
export MODEL_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
available_kib=$(awk '/MemAvailable:/ {print $2}' /proc/meminfo)
if [ "$available_kib" -lt 350000 ]; then
  echo "Less than 350 MB available before model preflight; inspect other services or VM sizing first." >&2
  exit 2
fi
"$release_dir/.venv/bin/python" "$release_dir/scripts/check_release.py" --output "$log_dir/preflight.json"
(cd "$release_dir/flask_app" && ../.venv/bin/python -m unittest discover -s tests -v)

if [ "$(readlink -f "$install_root/current")" != "$old_release" ]; then
  echo "The active release changed during preparation; no activation will be attempted." >&2
  exit 2
fi
activated=1
set_current "$release_dir"
systemctl restart eab-credit
"$release_dir/.venv/bin/python" "$release_dir/scripts/smoke_http.py" http://127.0.0.1:5001 --api-only --output "$log_dir/http-direct.json"
"$release_dir/.venv/bin/python" "$release_dir/scripts/smoke_http.py" "$SMOKE_BASE_URL" --output "$log_dir/http-first-start.json"
systemctl restart eab-credit
"$release_dir/.venv/bin/python" "$release_dir/scripts/smoke_http.py" "$SMOKE_BASE_URL" --output "$log_dir/http-after-restart.json"
systemctl show eab-credit -p ActiveState -p MainPID -p MemoryCurrent -p MemoryPeak -p MemoryMax > "$log_dir/service-resources.txt"
ps -eo pid,ppid,rss,comm,args | awk '/gunicorn|nginx/ && !/awk/' > "$log_dir/process-memory.txt"
free -m > "$log_dir/memory-after.txt"
available_after_kib=$(awk '/MemAvailable:/ {print $2}' /proc/meminfo)
if [ "$available_after_kib" -lt 100000 ]; then
  echo "Less than 100 MB VM headroom after verification; do not call this sizing sufficient." >&2
  false
fi
df -h / > "$log_dir/disk.txt"
ss -ltnp > "$log_dir/listeners.txt"
echo "Verified demo at $SMOKE_BASE_URL (loopback URLs require a tunnel for remote browsers)."
echo "nginx, service configuration, system packages and existing release files were left untouched. Evidence: $log_dir"
