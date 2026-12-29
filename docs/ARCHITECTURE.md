# Synapse Architecture

## 1. Overview

Synapse is a Personal Intelligence and Execution System designed to help individuals think, learn, remember, plan, and execute.

Its architecture is designed to support persistent personal memory, AI-assisted workflows, knowledge management, research, and visual project planning.

The initial release prioritizes a modular and maintainable architecture. Advanced infrastructure will be introduced as the product grows.

## 2. Architectural Principles

- **Modularity:** Keep application responsibilities separated into clear modules.
- **Scalability:** Design components so they can evolve independently when necessary.
- **Security:** Enforce authentication, authorization, and user-level data isolation.
- **Maintainability:** Prefer readable, testable code over premature optimization.
- **Extensibility:** Keep future integrations and AI capabilities in mind without implementing unnecessary infrastructure early.
- **User control:** Users should retain control over their personal memories and data.

## 3. Current Technology Stack

| Component | Technology |
|---|---|
| Backend API | Python, FastAPI |
| Database | PostgreSQL |
| ORM | SQLAlchemy |
| Database migrations | Alembic |
| Database driver | Psycopg 3 |
| Authentication | JWT access tokens backed by PostgreSQL session records |
| Password hashing | pwdlib with Argon2 |
| Configuration | Pydantic Settings |
| Testing | Pytest, HTTPX |
| Containerization | Docker Compose |

## 4. Current Backend Structure

```text
backend/
├── app/
│   ├── main.py
│   ├── config.py
│   ├── database.py
│   ├── security.py
│   ├── models/
│   │   ├── base.py
│   │   ├── user.py
│   │   └── memory.py
│   ├── schemas/
│   │   ├── user.py
│   │   └── memory.py
│   └── routers/
│       ├── auth.py
│       └── memory.py
└── tests/
    ├── conftest.py
    ├── test_api.py
    └── test_schemas.py
```

### Responsibilities

- `main.py`: Initializes the FastAPI application and registers routers.
- `config.py`: Centralizes environment-based application settings.
- `database.py`: Configures the PostgreSQL connection and SQLAlchemy sessions.
- `security.py`: Handles password hashing, verification, JWT creation, and authentication.
- `services/auth_sessions.py`: Creates and revokes persisted sessions; bearer tokens are not stored in PostgreSQL.
- `services/notifications.py`: Stages safe, idempotent in-app notifications in the source transaction.
- `models/`: Defines database entities and relationships.
- `schemas/`: Defines request validation and response serialization.
- `routers/`: Contains API endpoints and application-level request handling.
- `tests/`: Contains automated API and schema tests.

## 5. Current Database Design

### Users

Stores registered user accounts.

Key fields:
- `id`
- `email`
- `password_hash`
- `created_at`

### Memories

Stores user-created personal memories.

Key fields:
- `id`
- `title`
- `content`
- `category`
- `created_at`
- `is_archived`
- `user_id`

Each memory belongs to one user through a foreign-key relationship.

All memory operations must enforce user ownership.

## 6. Authentication and Authorization

The authentication flow uses:

1. User registration with password hashing.
2. Login with email and password verification.
3. JWT access-token generation and PostgreSQL session creation for new sign-ins; legacy pre-session JWTs remain valid only until their original expiry.
4. Token and active-session validation on protected endpoints.
5. Retrieval of the authenticated user.
6. User-scoped database queries.

The backend must never rely on a client-provided user ID to determine data ownership.

## 7. Current Request Flow

```text
Client
  |
  v
FastAPI Router
  |
  v
Authentication / Authorization
  |
  v
Pydantic Schema Validation
  |
  v
SQLAlchemy Session
  |
  v
PostgreSQL
  |
  v
Response Schema
  |
  v
Client
```

## 8. Account sessions and notifications

New authenticated sessions and their minimal lifecycle audit events are stored in PostgreSQL. Session revocation affects subsequent authorization checks; requests already authenticated before a concurrent revocation may finish. M4 in-app notifications are inserted in the same PostgreSQL transaction as supported task and automation terminal events, with user ownership and database idempotency constraints. They are a single-consumer projection, not a general-purpose event stream.

Profile and application preferences are separate account-owned records. `UserProfile` contains personal profile and avatar fields; `UserSettings` contains application preferences and supported notification choices. Profile/media APIs use the authenticated user and the Next.js BFF; uploaded images are bounded and restricted to PNG/JPEG/WebP. See `docs/PROFILE_SETTINGS.md` for the precise functional boundary and pending acceptance gates.

## 9. Planned Application Architecture

The following components represent the intended direction, not necessarily implemented functionality.

### Frontend
- Next.js
- TypeScript
- Tailwind CSS
- Reusable component system

### Backend
- FastAPI modular application
- PostgreSQL with pgvector
- Redis for caching and short-lived state
- Background workers for asynchronous tasks

### AI and Intelligence Layer
- Model routing and provider abstraction
- Structured memory and semantic retrieval
- Embedding generation
- Retrieval-augmented generation
- Multi-step AI workflows
- LangGraph for complex agent workflows

### Studio
- Persistent visual workspaces
- Canvas-based nodes and connectors
- Diagram and flowchart generation
- AI-assisted brainstorming

## 10. Future Infrastructure

Potential additions as the product scales:

- PostgreSQL with `pgvector` for hybrid structured and semantic memory.
- Redis for caching and short-lived state.
- Background workers for asynchronous ingestion and automation runs.
- LangGraph for multi-step agent workflows and model routing.
- MCP integrations, observability, and CI/CD pipelines.
