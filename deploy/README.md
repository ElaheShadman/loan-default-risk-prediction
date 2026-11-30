# VM deployment

This installer targets **Debian 13 (Trixie), x86_64, Python 3.13**, with systemd. It installs a versioned release under `/opt/eab-credit/releases/`, runs Gunicorn as the `eab-credit` service account, and serves the built portal through nginx. Model-library versions come from the app requirements and must match `lending_artifacts/metadata.json`. The VM does not need Node.js or Kaggle data.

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
sudo bash /tmp/eab-credit-install.sh /tmp/eab-credit-COMMIT.tar.gz SHA256
```

The installer verifies the archive, creates an isolated Python environment, checks dependency compatibility and model predictions, runs backend tests, and switches `/opt/eab-credit/current` only after preflight succeeds. It then checks the HTTP service, restarts it, and checks predictions again. A failed activation restores the previous release and saved configuration. Verification logs live under `/opt/eab-credit/verification/RELEASE/`.

The first-install nginx template listens on **127.0.0.1:8080**, and Gunicorn listens on **127.0.0.1:5001**. Access it from your laptop through an SSH tunnel:

```bash
ssh -N -L 8080:127.0.0.1:8080 USER@VM_HOST
```

Open http://127.0.0.1:8080 locally. For public access, configure your domain and TLS in the nginx site and run the HTTP check against that origin. The installer does not change firewall rules.

If the VM already has an enabled EAB nginx site, preserve its domain/TLS configuration:

```bash
sudo env PRESERVE_NGINX=1 SMOKE_BASE_URL=https://YOUR_DOMAIN bash /tmp/eab-credit-install.sh /tmp/eab-credit-COMMIT.tar.gz SHA256
```

The installer keeps the previous `current/frontend-dist` path available for existing sites. The new template uses `current/flask_app/frontend/dist`. `WHEELHOUSE=/path/to/wheels` optionally installs packages from a prepared offline wheel directory.

## Check and restart

```bash
sudo systemctl status eab-credit
sudo journalctl -u eab-credit -n 100 --no-pager
sudo nginx -t
/opt/eab-credit/current/.venv/bin/python /opt/eab-credit/current/scripts/smoke_http.py http://127.0.0.1:8080
sudo systemctl restart eab-credit
```

The service uses one Gunicorn worker and one model inference thread, with a 650 MB service memory cap. The installer checks available VM memory and records process usage; confirm those measurements on your VM.

To roll back manually, use the previous release path recorded in the verification log, switch the symlink atomically, and restart:

```bash
sudo ln -s /opt/eab-credit/releases/PREVIOUS_RELEASE /opt/eab-credit/current.rollback
sudo mv -Tf /opt/eab-credit/current.rollback /opt/eab-credit/current
sudo systemctl restart eab-credit
```

Run the HTTP check after rollback. Local bundle and application checks do not replace validation on the target Linux VM.
