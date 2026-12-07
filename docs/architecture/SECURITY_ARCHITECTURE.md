# Security Architecture

## Threat Model
| Asset | Threat | Impact | Mitigation |
|-------|--------|--------|------------|
| **Backend API** | Unauthorized data access | Data leakage, privacy breach | JWT authentication for protected endpoints; public dashboards are read‑only and rate‑limited. |
| | Injection attacks (SQL, command) | Data corruption, privilege escalation | Parameterised queries only; no string interpolation of user input. |
| | Denial‑of‑Service | Service unavailability | Rate limiting per IP/user, request size limits, circuit‑breaker for downstream DB failures. |
| **Database** | Over‑privileged credentials | Full data compromise | Separate DB users: `etl_user` (WRITE), `api_user` (READ‑ONLY on analytics schema), `admin_user` (restricted, used only for migrations). |
| | Data exfiltration via AI | Exposure of raw rows | AI service uses whitelisted views; result sets capped at 500 rows; no unrestricted SELECT. |
| **CI/CD Pipeline** | Credential leakage | Unauthorized DB access | Secrets stored in GitHub Encrypted Secrets; never written to repo. |
| | Supply‑chain attack | Malicious code execution | Dependency scanning, signed commits, automated lint/security checks in GitHub Actions. |
| **Frontend** | XSS/CSRF | Session hijacking | CSP headers, same‑origin policy, sanitise any HTML rendered from API data. |

## Security Controls
1. **Authentication & Authorization**
   * JWT issued by Auth0 (or similar) for any endpoint that mutates state or exposes detailed analytics (AI, skill‑gap).
   * Scopes define access (`analytics:read`, `ai:query`, `skillgap:analyze`). Public KPI dashboards are unauthenticated.
2. **Transport Security**
   * Enforce HTTPS everywhere (frontend hosted on Netlify/Vercel, backend behind OCI Load Balancer with TLS). 
3. **Input Validation**
   * Pydantic models for all request bodies.
   * Strict whitelist of allowed query parameters for AI and analytics.
4. **Database Hardening**
   * Network firewall rules: only backend IP range can connect.
   * Oracle Autonomous DB IAM authentication (no password stored).
5. **Logging & Auditing**
   * Structured JSON logs with request_id, user_id, endpoint, outcome.
   * Audit log of AI queries and skill‑gap analyses.
6. **Rate Limiting & Throttling**
   * FastAPI middleware limits: 60 requests/min per IP for public endpoints; 30/min for AI/skill‑gap.
7. **Secret Management**
   * GitHub Secrets for DB connection strings, API keys.
   * Runtime env variables injected via Docker/OCI Container.
8. **Dependency Security**
   * `pip-audit` run in CI; automatic PR for vulnerable packages.

## Security Boundary Diagram
```mermaid
flowchart LR
    User -->|HTTPS| Frontend
    Frontend -->|HTTPS| FastAPI
    FastAPI -->|IAM Auth| OracleDB[Oracle Autonomous DB]
    FastAPI -->|GitHub Secrets| OCI[OCI Services]
    subgraph "Security Controls"
        Auth[Auth0 JWT]
        Rate[Rate Limiter]
        GW[API Gateway (TLS)]
    end
    User -.-> Auth
    FastAPI -.-> Rate
    FastAPI -.-> GW
```

## Future Enhancements
* WAF (Web Application Firewall) in front of the API.
* Automated vulnerability scanning of container images.
* Role‑based DB users per micro‑service if we later split the monolith.
