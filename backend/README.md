# Weeklyreport Backend

FastAPI backend for the desktop operations weekly report dashboard. It stores imported weekly ticket files, classifies rows with an OpenAI-compatible LLM endpoint, publishes immutable weekly versions, serves dashboard snapshots, and keeps audit logs for admin actions.

## Stack

| Layer | Choice |
| --- | --- |
| API | FastAPI |
| Database | PostgreSQL 16 via SQLAlchemy 2 |
| Migrations | Alembic |
| Cache | Redis, optional |
| Tests | pytest + SQLite fixtures |

## Quick Start

```bash
cd backend
cp .env.example .env
docker compose up -d db redis
python -m pip install -e ".[dev]"
alembic upgrade head
python -m app.scripts.seed
uvicorn app.main:app --reload
```

The API will listen on `http://localhost:8000`. The default seeded admin account uses `ADMIN_USERNAME` and `ADMIN_PASSWORD` from `.env`.

## Configuration

Important environment variables:

| Name | Purpose |
| --- | --- |
| `DATABASE_URL` | SQLAlchemy URL. Docker uses `postgresql+psycopg://weeklyreport:weeklyreport@db:5432/weeklyreport`. |
| `REDIS_URL` | Redis URL for dashboard cache. Set it blank to disable cache. |
| `FRONTEND_ORIGIN` | Allowed browser origin for cookie-based admin calls. |
| `JWT_SECRET` | Signing key for the admin session cookie. Change before production. |
| `LLM_BASE_URL` | OpenAI-compatible base URL, for example `https://api.openai.com/v1`. |
| `LLM_API_KEY` | API key for classification. Blank keeps imports in manual-review mode. |
| `LLM_MODEL` | Chat completions model used by the classifier. |
| `ADMIN_USERNAME` / `ADMIN_PASSWORD` | Seeded admin credentials. |

## Database

Run migrations:

```bash
cd backend
alembic upgrade head
```

Create an admin user and demo week data:

```bash
cd backend
python -m app.scripts.seed
```

`seed_database` is idempotent: re-running it will not duplicate the admin user or the demo `2026-W27` dashboard.

## API Shape

Public endpoints:

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/healthz` | Liveness check |
| `GET` | `/api/public/weeks` | Week selector data |
| `GET` | `/api/public/dashboard?weekKey=2026-W27` | Dashboard payload for one week |

Admin endpoints use the `weeklyreport_session` HTTP-only cookie returned by login:

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/admin/auth/login` | Login with username and password |
| `POST` | `/api/admin/auth/logout` | Clear session |
| `GET` | `/api/admin/me` | Current user |
| `GET` | `/api/admin/import-template?format=xlsx` | Download import template |
| `POST` | `/api/admin/imports` | Upload `.xlsx`, `.xlsm`, or `.csv` weekly tickets |
| `GET` | `/api/admin/imports?weekKey=2026-W27&status=draft` | List import batches |
| `GET` | `/api/admin/imports/{batch_id}` | Inspect parsed rows |
| `PATCH` | `/api/admin/imports/{batch_id}/rows` | Fix rows and categories |
| `POST` | `/api/admin/imports/{batch_id}/publish` | Publish a valid batch as the active weekly version |
| `GET` | `/api/admin/week-versions?weekKey=2026-W27` | List versions for a week |
| `POST` | `/api/admin/week-versions/{version_id}/rollback` | Reactivate an archived version |
| `GET` | `/api/admin/audit-logs` | Recent audit trail |
| `GET` / `POST` / `PATCH` | `/api/admin/users` | User management |

## Import Rules

Import files must contain one ISO week only and include these Chinese column names:

| Column | Required | Notes |
| --- | --- | --- |
| `日期` | Yes | `YYYY-MM-DD` or Excel date |
| `科室` | Yes | Department name |
| `问题描述` | Yes | Ticket description |
| `区域` | No | Empty values become `—` |

When the LLM is not configured, valid rows are still parsed but marked `needs_review`; an editor must confirm `final_category` before publishing.

## Tests

```bash
cd backend
python -m pytest
```

Tests use an in-memory SQLite database with dependency overrides, so PostgreSQL and Redis do not need to be running for the test suite.
