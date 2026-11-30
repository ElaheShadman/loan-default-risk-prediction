# VM deployment

This installer targets **Debian 13 (Trixie), x86_64, Python 3.13**, with systemd. It installs a versioned release under `/opt/eab-credit/releases/`, runs Gunicorn as the `eab-credit` service account, and serves the built portal through nginx. Model-library versions come from the app requirements and must match `lending_artifacts/metadata.json`. The VM does not need Node.js or Kaggle data.

This is an **update of the existing running EAB deployment**, not a fresh VM setup. It requires the active `eab-credit` service to use `/opt/eab-credit/current/flask_app` and `/opt/eab-credit/current/.venv/bin/gunicorn`. It checks the live app's health and available disk space before creating a candidate release. Existing service configuration, system packages, accounts, old releases and Python environments are preserved.

Linux uses **xgboost-cpu 3.4.1**, the same model version without NVIDIA/CUDA dependencies. Pip caching is disabled during installation. Package staging uses the candidate release's `.pip-tmp` directory on the `/opt/eab-credit` filesystem, avoiding small RAM-backed `/tmp` mounts. The disk-space check applies to that release filesystem. The new release gets its own environment because the older live environment may contain incompatible model-library versions; it is never overwritten or deleted.

**Your nginx configuration is preserved unconditionally.** The installer never installs or upgrades nginx, writes its configuration or site links, or reloads/restarts its service. It only checks that nginx is installed and that `nginx -t` succeeds. The included nginx and systemd templates are reference material; the installer never applies them. Rollback restores the active release symlink and restarts the existing EAB service.

Your existing nginx site must already route this application to `127.0.0.1:5001`, and either proxy the frontend to Flask or serve the EAB release's frontend directory. Before deployment, inspect the existing setup and adapt the app to it if necessary.

## Prepare locally

Install the Python requirements and frontend dependencies as described in the repository README. Build and verify the app:

```bash
npm --prefix flask_app/frontend run build
.venv/bin/python scripts/check_release.py
```

Commit your changes, then create the bundle:

```bash
.venv/bin/python scripts/package_release.py
```

The command builds the frontend, verifies artifact hashes and example predictions, and writes a compressed bundle and SHA256 sidecar to `release-bundles/`. Its manifest records the source commit, model commit, target platform, and checksums of every included file. Source, artifacts, and dependencies must be reviewed together.

For a local test of uncommitted changes, use `--allow-dirty`. Such bundles are labelled previews and the VM installer rejects them. After retraining, review the examples, run `scripts/update_smoke_fixtures.py`, and commit the new artifacts and fixtures before packaging.

## Install on the VM

Replace `COMMIT`, `SHA256`, `USER`, and `VM_HOST` below with the values for your bundle and VM. The packaging command prints the exact bundle path and checksum.

```bash
scp release-bundles/eab-credit-COMMIT.tar.gz USER@VM_HOST:/tmp/
scp deploy/install-vm.sh USER@VM_HOST:/tmp/eab-credit-install.sh
ssh USER@VM_HOST
sudo env SMOKE_BASE_URL=https://YOUR_EXISTING_DOMAIN bash /tmp/eab-credit-install.sh /tmp/eab-credit-COMMIT.tar.gz SHA256
```

`SMOKE_BASE_URL` is required and must identify this application's existing nginx origin. There is no default origin and no nginx setup step. The installer verifies the archive, creates an isolated Python environment, checks dependency compatibility and model predictions, runs backend tests, and switches `/opt/eab-credit/current` only after preflight succeeds. It then restarts the existing EAB service and checks HTTP predictions, followed by another restart check. A failed activation switches back to the previous release and restarts EAB; configuration remains untouched. Verification logs live under `/opt/eab-credit/verification/RELEASE/`.

Use the final HTTPS URL when the site redirects HTTP to HTTPS. The checker also resolves redirects using its GET health request before sending scoring POSTs, and reports the status and response body when an endpoint returns non-JSON. A direct Gunicorn API check runs before the public-origin check to distinguish app failures from routing failures.

Gunicorn listens on **127.0.0.1:5001**. If your existing nginx site listens on loopback port 8080, access it from your laptop through an SSH tunnel:

```bash
ssh -N -L 8080:127.0.0.1:8080 USER@VM_HOST
```

Open http://127.0.0.1:8080 locally. For a loopback site, set the installer origin accordingly:

```bash
sudo env SMOKE_BASE_URL=http://127.0.0.1:8080 bash /tmp/eab-credit-install.sh /tmp/eab-credit-COMMIT.tar.gz SHA256
```

Existing public domain and TLS settings are used as they stand. The installer keeps the previous `current/frontend-dist` path available for existing sites; the frontend also exists at `current/flask_app/frontend/dist`. `WHEELHOUSE=/path/to/wheels` optionally installs packages from a prepared offline wheel directory. Firewall rules are unchanged.

## Check and restart

```bash
sudo systemctl status eab-credit
sudo journalctl -u eab-credit -n 100 --no-pager
sudo nginx -t
/opt/eab-credit/current/.venv/bin/python /opt/eab-credit/current/scripts/smoke_http.py https://YOUR_EXISTING_DOMAIN
sudo systemctl restart eab-credit
```

The included service reference uses one Gunicorn worker and one model inference thread, with a 650 MB memory cap. The updater preserves your actual service settings. It checks available VM memory and records process usage; confirm those measurements on your VM.

To roll back manually, use the previous release path recorded in the verification log, switch the symlink atomically, and restart:

```bash
sudo ln -s /opt/eab-credit/releases/PREVIOUS_RELEASE /opt/eab-credit/current.rollback
sudo mv -Tf /opt/eab-credit/current.rollback /opt/eab-credit/current
sudo systemctl restart eab-credit
```

Run the HTTP check after rollback. Local bundle and application checks do not replace validation on the target Linux VM.
