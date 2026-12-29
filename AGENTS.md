# Synapse agent guidance

Synapse is a personal intelligence and execution system. Its current architecture is FastAPI + SQLAlchemy/Alembic + PostgreSQL, with a Next.js frontend and server-side BFF. Backend code lives in `backend/app`, tests in `backend/tests`, migrations in `migrations/versions`, and project operations/design notes in `docs`.

## Engineering rules

- Follow nearby Python and TypeScript conventions. Keep API schemas, BFF forwarding, and UI types consistent; keep secrets server-side.
- PostgreSQL is the durable application store. Use Alembic for schema changes; never create/drop user tables during application startup. Keep transaction ownership explicit, roll back failed transactions, and preserve user/automation ownership in every query.
- Authenticate through the existing server-side session/BFF flow. Enforce authorization and user scoping in the backend, not only in the UI. Never store plaintext credentials or log tokens, passwords, private user content, or secret values.
- Load secrets from environment configuration; commit placeholders only. Keep test databases isolated from development and production databases.
- Preserve all pre-existing modified, staged, and untracked work. Never reset, clean, stash, overwrite, stage, commit, or push unless the user explicitly requests that action. Do not push until Phase 6 is complete.

## Verification workflow

Implement → test → critically review → improve → retest. Run targeted tests first, then relevant full suites, frontend typecheck/lint/build as applicable, and `git diff --check`. Report checks that could not run and distinguish host/user results from checks run here.

Phase 6 implementation batches are M3+M4, then M5+M6, then M7. Do not begin a later batch before its predecessors are accepted.
