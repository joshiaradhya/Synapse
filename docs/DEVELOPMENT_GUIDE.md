# Synapse Development Guide

## 1. Prerequisites

The following tools are required for backend development:

- Python 3.14
- Git
- Docker Desktop
- PostgreSQL (provided through Docker Compose)
- pip

A Python virtual environment is recommended.

## 2. Project Setup

Clone the repository:

```bash
git clone <YOUR_GITHUB_REPOSITORY_URL>
cd Synapse
```

Create a virtual environment:

```bash
python3.14 -m venv .venv
```

Activate it:

```bash
source .venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

## 3. Environment Configuration

Create a `.env` file in the project root.

Required configuration:

```env
POSTGRES_USER=synapse
POSTGRES_PASSWORD=your-local-database-password
POSTGRES_DB=synapse_db
POSTGRES_HOST=localhost
POSTGRES_PORT=5432

JWT_SECRET_KEY=your-generated-secret
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
```

Generate a strong JWT secret locally:

```bash
python -c "import secrets; print(secrets.token_urlsafe(64))"
```

Never commit `.env` or expose secrets in source code, logs, documentation, or public repositories.

## 4. Start the Database

Start Docker Desktop.

From the project root, run:

```bash
docker compose up -d
```

Check the running container:

```bash
docker ps
```

Check PostgreSQL readiness:

```bash
docker exec synapse-db pg_isready -U synapse -d synapse_db
```

To stop the database without deleting its persistent data:

```bash
docker compose stop
```

To start it again:

```bash
docker compose up -d
```

Do not use `docker compose down -v` unless intentionally deleting the database volume and its contents.

## 5. Database Migrations

Synapse uses Alembic to manage database schema changes.

Check the current migration:

```bash
alembic current
```

List available migration heads:

```bash
alembic heads
```

View migration history:

```bash
alembic history
```

Apply pending migrations:

```bash
alembic upgrade head
```

Verify the schema matches SQLAlchemy models:

```bash
alembic check
```

## 6. Start the Backend Server

```bash
.venv/bin/python -m uvicorn backend.app.main:app --reload
```

API base URL: `http://127.0.0.1:8000`
OpenAPI docs: `http://127.0.0.1:8000/docs`

## 7. Frontend Development (Next.js)

Requires Node.js 20+ (LTS recommended).

```bash
cp frontend/.env.example frontend/.env.local
npm --prefix frontend install
npm --prefix frontend run dev
```

Frontend URL: `http://127.0.0.1:3000`

Checks:

```bash
npm --prefix frontend run typecheck
npm --prefix frontend run lint
npm --prefix frontend run build
```

## 8. Running Tests

```bash
.venv/bin/pytest backend/tests -v
```

*(Note: run against `backend/tests` directly rather than bare `pytest` so standalone helper script `backend/test_db.py` is not collected.)*