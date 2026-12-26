# Synapse

**Personal Intelligence & Execution System**

*Think. Learn. Remember. Execute.*

Synapse is an AI-powered personal intelligence platform designed to connect personal knowledge, long-term memory, learning, research, planning and execution in one environment.

## Vision

Most productivity tools manage isolated tasks, notes or conversations. Synapse aims to connect these activities through persistent, user-controlled memory and intelligent workflows.

The long-term goal is to build a system that understands a user's knowledge, projects, goals and working context.

## Core Modules

| Module | Purpose |
|---|---|
| Home | Personal dashboard and overview |
| AI Workspace | Context-aware AI interaction |
| Memory | Persistent personal memory |
| Knowledge | Structured knowledge management |
| Tasks & Goals | Planning and execution |
| Studio | Visual brainstorming and system design |
| Research | Research assistance and exploration |
| Learning | Personalized learning workflows |
| Integrations | External application connections |
| Automations | Workflow automation |
| Activity | Timeline of user activity |
| Settings | Account and application configuration |

## Technology Stack

### Backend
- Python
- FastAPI
- SQLAlchemy
- PostgreSQL
- Alembic
- Pydantic
- JWT authentication
- Argon2 password hashing

### Infrastructure
- Docker
- Docker Compose
- Git and GitHub
- Pytest

### Planned Frontend
- Next.js
- TypeScript
- Tailwind CSS

## Current Development Status

The initial authenticated backend milestone includes:

- User registration and login
- Password hashing
- JWT-based authentication
- User-scoped memory CRUD
- Memory pagination and category filtering
- PostgreSQL persistence
- Database migrations
- Automated API and schema tests

The initial backend currently has 20 passing automated tests.

## Project Structure

```text
Synapse/
├── backend/
│   ├── app/
│   │   ├── models/
│   │   ├── routers/
│   │   ├── schemas/
│   │   ├── config.py
│   │   ├── database.py
│   │   ├── security.py
│   │   └── main.py
│   ├── tests/
│   └── ...
├── migrations/
│   └── versions/
├── docs/
├── compose.yml
├── requirements.txt
├── alembic.ini
└── README.md
```

## Local Development Setup

### 1. Clone the repository

```bash
git clone <YOUR_GITHUB_REPOSITORY_URL>
cd Synapse
```

### 2. Create a virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Create a `.env` file in the project root.

Configure the required PostgreSQL and JWT variables:

```env
POSTGRES_USER=synapse
POSTGRES_PASSWORD=your_database_password
POSTGRES_DB=synapse_db
POSTGRES_HOST=localhost
POSTGRES_PORT=5432

JWT_SECRET_KEY=your_generated_secret
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
```

Generate a JWT secret using:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Never commit `.env` or expose secrets.

### 5. Start PostgreSQL

Ensure Docker Desktop is running.

```bash
docker compose up -d
```

### 6. Apply database migrations

```bash
alembic upgrade head
```

### 7. Start the backend

```bash
python -m uvicorn backend.app.main:app --reload
```

The API runs at:

`http://127.0.0.1:8000`

Interactive API documentation:

`http://127.0.0.1:8000/docs`

## Running Tests

```bash
pytest -v
```

## Project Philosophy

- Persistent and user-controlled memory.
- Modular and maintainable architecture.
- Privacy and security by design.
- Incremental development.
- Human approval for consequential actions.
- Scalable foundations without premature infrastructure complexity.

## Development Status

Synapse is actively under development. Features and architecture may evolve as the project progresses.