# Deployment Architecture

## Overview
The system consists of three primary deployable artefacts:
1. **React Frontend** – static site built with Vite, hosted on a CDN (Netlify, Vercel, or OCI Object Storage + CDN). HTTPS is enforced via the provider.
2. **FastAPI Backend** – containerised Python application (Docker) running on OCI Compute or an OCI Container Instance with a managed load balancer.
3. **Oracle Autonomous Database** – Always Free tier (up to 20 GB) for development; upgrade to paid tier for production.

## Deployment Flow
```mermaid
flowchart TD
    subgraph CI[GitHub Actions CI]
        BuildFrontend[Build Frontend]
        BuildBackend[Build Backend Docker Image]
        Lint[Run Lint & Security Scans]
        Test[Run Unit Tests]
    end
    subgraph CD[GitHub Actions CD]
        DeployFrontend[Deploy Frontend to Netlify/Vercel]
        DeployBackend[Push Docker Image to OCI Registry & Deploy to OCI Compute/Container]
    end
    BuildFrontend --> DeployFrontend
    BuildBackend --> DeployBackend
    Lint --> Test
    Test --> BuildFrontend
    Test --> BuildBackend
```

### Frontend
* **Build** – `npm run build` produces a static `dist/` folder.
* **Hosting Options**:
  * **Free tier** – Netlify or Vercel (automatic HTTPS, global CDN).
  * **OCI** – Object Storage bucket + CDN Edge Service for full‑stack control.
* **Environment Variables** – API base URL injected at build time via `.env.production`.

### Backend
* **Container** – Dockerfile installs Python 3.11, FastAPI, `uvicorn[standard]`, and required libraries.
* **Runtime** – OCI Container Instances (serverless) or OCI Compute VM with systemd service.
* **Load Balancer** – OCI Load Balancer terminates TLS, forwards to backend pods.
* **Secrets** – DB connection string, Auth0 client secret stored in OCI Vault and injected as env vars.
* **Scaling** – Start with a single instance; enable auto‑scaling based on CPU utilization when load grows.

### Database
* **Provisioning** – Oracle Autonomous DB (Always Free for dev). Use separate dedicated users for ETL and API.
* **Network** – Private endpoint reachable only from the OCI VCN where the backend lives.
* **Backup** – Automated daily backups (Free tier provides 7‑day retention). For production, enable RMAN backups.

### CI/CD Details
* **GitHub Actions** workflow triggers on `push` to `main`.
* **Jobs**:
  * `lint` – `npm run lint` and `pylint`.
  * `test` – Jest for frontend, `pytest` for backend, `pytest‑asyncio` for FastAPI.
  * `build` – Frontend artefacts uploaded as an artifact, backend Docker image built and pushed to OCI Registry.
  * `deploy` – Uses OCI CLI (`oci os object put`, `oci container instances create`) or Netlify/Vercel CLI.
* **Secrets** – Stored in GitHub repository settings (masked). No secrets are committed.

### Cost‑Conscious Choices
* Leverage Always Free resources where possible.
* Use serverless OCI Container Instances to pay per‑second only when traffic exists.
* Static frontend on Netlify free tier eliminates compute cost.
* Enable request‑level logging only for error paths to minimise log volume.

### Failure Boundaries & Rollback
* **Frontend** – Atomic deploy; if the new version fails health checks, Netlify/Vercel auto‑reverts.
* **Backend** – Blue‑green deployment: spin up new container version, run health probe, then shift traffic. If health fails, keep old version running.
* **Database** – Point‑in‑time restore from autonomous backup.

The architecture is deliberately simple to start, with clear upgrade paths (e.g., adding a caching layer, scaling the backend horizontally, or moving to a micro‑service split) when usage metrics justify it.
