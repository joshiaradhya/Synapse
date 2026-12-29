# Synapse M7 — Production Deployment Guide (Closed Beta)

Single-VPS deployment architecture: **Caddy (TLS + security headers)** → **Next.js BFF (`frontend:3000`)** + **FastAPI (`backend:8000`)** → **PostgreSQL 17 (`db:5432`)** on a private Docker bridge network (`synapse_internal`). Only ports `80` and `443` are published publicly.

## Disabled by Default in Closed Beta
- **External MCP & STDIO:** Left empty/disabled in `compose.prod.yml` until a real egress proxy and verified OS sandbox are deployed.
- **Payments & self-service upgrades:** Not implemented (`self_service_upgrades_enabled: false`).
- **Google OAuth:** Disabled until production credentials and redirect URI are verified.
- **Ollama:** Disabled cleanly unless `OLLAMA_BASE_URL` (HTTPS only, private tunnel/host) and `OLLAMA_CHAT_MODEL` are explicitly supplied. Never expose raw port `11434` publicly.
- **Signup restriction:** Restrict access during closed beta via Caddy basic auth, VPN/Tailscale, or firewall allowlisting until invite-only registration tokens are added.

## First-Time Provisioning (Ubuntu 24.04 LTS, 2 vCPU / 4 GB RAM / 40 GB SSD)
1. Configure DNS `A`/`AAAA` records for `SYNAPSE_DOMAIN` and `SYNAPSE_API_DOMAIN` pointing to the VPS.
2. Enable host firewall allowing only SSH (`22`), HTTP (`80`), and HTTPS (`443`).
3. Install Docker Engine and the Compose plugin.
4. Clone the repository and create `deploy/.env.prod` from `deploy/.env.prod.example` (`chmod 600`), populating fresh random `POSTGRES_PASSWORD` (≥16 chars) and `JWT_SECRET_KEY` (≥32 bytes).
5. Start PostgreSQL first and wait until healthy:
   ```sh
   docker compose -f compose.prod.yml --env-file deploy/.env.prod up -d db
   ```
6. Run Alembic migrations explicitly (never executed at app startup):
   ```sh
   docker compose -f compose.prod.yml --env-file deploy/.env.prod run --rm --no-deps backend alembic upgrade head
   docker compose -f compose.prod.yml --env-file deploy/.env.prod run --rm --no-deps backend alembic current
   docker compose -f compose.prod.yml --env-file deploy/.env.prod run --rm --no-deps backend alembic check
   ```
   Expected head: `41a6c9e2bd70 (head)`.
7. Build and start the full stack:
   ```sh
   docker compose -f compose.prod.yml --env-file deploy/.env.prod up -d --build
   ```
8. Verify TLS and health:
   - `curl -fsS https://$SYNAPSE_API_DOMAIN/health/live`
   - `curl -fsS https://$SYNAPSE_API_DOMAIN/health/ready`
   - Confirm `/docs` and `/openapi.json` return `404` through Caddy.
   - Verify `/login`, `HttpOnly`/`Secure`/`SameSite=Lax` cookies, CSRF, Light/Dark mode, and `/subscriptions`.

## Routine Upgrades, Backups, Restore & Rollback
Follow `docs/DATABASE_OPERATIONS.md`:
- Always take and verify an encrypted off-host `pg_dump -Fc` backup + SHA-256 checksum **before** migrating.
- When restoring via `pg_restore --no-owner` as a superuser, reassign table/sequence ownership in the target database to `POSTGRES_USER` before running Alembic.
- Production migrations are **forward-only**. Do not run `alembic downgrade` on populated production data; roll back by redeploying a forward-compatible image or restoring a verified backup into a new isolated database.
