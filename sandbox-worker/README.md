# Isolated External Sandbox Execution Worker

Separate FastAPI control-plane service implementing `POST /v1/jobs`, `GET /v1/jobs/{job_id}`, and `GET /healthz` for `RemoteSandboxHttpProvider`.

## Isolation & Security Model

- **Selected Boundary:** gVisor (`--runtime=runsc`) on Linux Docker hosts.
- **Fail-Closed Guarantee:** `HardenedContainerRunner` verifies `runsc` is registered in Docker before executing any job. If `runsc` is unavailable (such as native Windows without WSL2 + gVisor), execution fails closed (`infrastructure_error`) and never downgrades to ordinary `runc` Docker.
- **Container Hardening:** `--network=none`, `--read-only`, `--tmpfs /tmp:rw,noexec,nosuid,size=32m`, `--user 65534:65534`, `--cap-drop=ALL`, `--security-opt=no-new-privileges:true`, `--pids-limit`, `--memory`, `--cpus`, and `--ulimit fsize`.
- **No Production DB Access:** The worker has no `DATABASE_URL` and only executes SQL against disposable ephemeral `postgres:16.6-alpine3.20` / `mysql:8.0.40` containers seeded with synthetic datasets (`runtimes/{postgresql,mysql}/jobs_sample_v1.sql`).

## Pinned Runtimes

- Python: `python:3.11.11-alpine3.20`
- JavaScript: `node:20.18.1-alpine3.20`
- Java: `eclipse-temurin:17.0.13_11-jdk-alpine`
- PostgreSQL: `postgres:16.6-alpine3.20`
- MySQL: `mysql:8.0.40`

## Linux / WSL2 Native Worker Setup

For local development on Windows + Ubuntu WSL2 (keeping Docker Desktop untouched):

1. Install Docker Engine inside Ubuntu WSL2 and add your Linux user to the `docker` group (`sudo usermod -aG docker $USER`) so the worker can invoke `docker` without `sudo`.
2. Install gVisor (`runsc`) and register it in `/etc/docker/daemon.json`, then restart Docker.
3. Verify non-root Docker and `runsc`:
   ```bash
   docker info --format '{{json .Runtimes}}'
   ```
4. Configure `.env` from `.env.example` with a strong `SANDBOX_API_KEY` and `WORKER_HOST=127.0.0.1` (if Docker uses `systemd` cgroup v2 without `--systemd-cgroup` in `/etc/docker/daemon.json`, set `SANDBOX_ENABLE_PIDS_LIMIT=false`; `--ulimit=nproc` still enforces process limits).
5. Create a Python virtual environment inside Ubuntu WSL2 (e.g. `~/.venvs/sandbox-worker`) and install dependencies:
   ```bash
   python3 -m venv ~/.venvs/sandbox-worker
   ~/.venvs/sandbox-worker/bin/pip install -r requirements.txt
   ```
6. Pull pinned images:
   ```bash
   docker pull python:3.11.11-alpine3.20 node:20.18.1-alpine3.20 eclipse-temurin:17.0.13_11-jdk-alpine postgres:16.6-alpine3.20 mysql:8.0.40
   ```
7. Start the worker bound to localhost (`127.0.0.1:8090`):
   ```bash
   ~/.venvs/sandbox-worker/bin/uvicorn app.main:app --host 127.0.0.1 --port 8090
   ```
8. Verify health from Windows or WSL2: `GET http://127.0.0.1:8090/healthz` (`runtime_available: true`, `runtime: "runsc"`).

> **Security Note — Docker Socket Privileges:** The FastAPI worker runs on the host (in Ubuntu WSL2) and communicates with the Docker daemon via `/var/run/docker.sock` (through the `docker` group). Access to the Docker daemon is **root-equivalent on the WSL2 host** because anyone who can create containers via the socket could mount host paths or run privileged containers. Therefore:
> - Bind the worker to `127.0.0.1:8090` (localhost only) and never expose it publicly without TLS + strong `SANDBOX_API_KEY`.
> - **Never** mount `/var/run/docker.sock` into learner containers; learner containers always run with `--runtime=runsc`, `--network=none`, `--read-only`, `--user 65534:65534`, `--cap-drop=ALL`, and `--security-opt=no-new-privileges:true`.

## Backend Integration

In the main backend `.env`, configure:
- `SANDBOX_PROVIDER=remote_http`
- `SANDBOX_API_URL=http://127.0.0.1:8090`
- `SANDBOX_API_KEY=<same-secret>`

*(Keep `SANDBOX_PROVIDER=none` in production until the Linux + gVisor host is provisioned and verified.)*

## Cost & Hosting Assessment

- **Local / WSL2:** \$0 (open-source Docker + gVisor).
- **Production:** Requires a Linux VM/VPS supporting gVisor (`runsc`) or Firecracker (e.g., ~\$6–\$20/month small VPS such as Hetzner/DigitalOcean/Fly). Standard PaaS web dynos (Render Web Services) do not expose Docker-in-Docker with `runsc`.
- **Queue Limitation:** Uses an in-process `asyncio.Queue` (zero-cost, no Redis). Suitable for single-instance worker deployments; jobs queued in memory do not survive worker restarts.
