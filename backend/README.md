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
python -m app.scripts.normalize_departments
python -m app.scripts.seed
uvicorn app.main:app --reload
```

The API will listen on `http://localhost:8000`. The default seeded admin account uses `ADMIN_USERNAME` and `ADMIN_PASSWORD` from `.env`.

If you want Docker Compose to run the API container too, use:

```bash
cd backend
cp .env.example .env
docker compose up -d --build
```

In this mode `docker-compose.yml` overrides `DATABASE_URL` and `REDIS_URL` to use the internal service names `db` and `redis`, while `.env` can still keep `localhost` values for local `uvicorn` development.

## Configuration

Important environment variables:

| Name | Purpose |
| --- | --- |
| `DATABASE_URL` | Optional explicit SQLAlchemy URL, primarily for local development and tests. |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_HOST` / `POSTGRES_PORT` / `POSTGRES_DB` | Connection fields used when `DATABASE_URL` is absent. Production uses these so special characters in passwords are encoded by SQLAlchemy instead of being interpolated into a URL. |
| `REDIS_URL` | Redis URL for dashboard cache. Set it blank to disable cache. |
| `FRONTEND_ORIGIN` | Allowed browser origin for cookie-based admin calls. |
| `JWT_SECRET` | Signing key for the admin session cookie. Change before production. |
| `SESSION_COOKIE_SECURE` | Set `true` when the site is served over HTTPS. Keep `false` for local HTTP. |
| `LLM_BASE_URL` | OpenAI-compatible base URL, for example `https://api.openai.com/v1`. |
| `LLM_API_KEY` | API key for classification. Blank keeps imports in manual-review mode. |
| `LLM_MODEL` | Chat completions model used by the classifier. |
| `ADMIN_USERNAME` / `ADMIN_PASSWORD` | Seeded admin credentials. |
| `UPLOAD_DIR` | Persistent directory for incomplete resumable uploads. |
| `MAX_UPLOAD_SIZE` | Maximum declared upload size in bytes. Defaults to 100 MiB. |
| `UPLOAD_SESSION_TTL_HOURS` | Hours to retain incomplete upload sessions. Defaults to 24. |

## Database

Run migrations:

```bash
cd backend
alembic upgrade head
```

Seed the canonical department index and normalize existing import rows and tickets:

```bash
cd backend
python -m app.scripts.normalize_departments
```

The normalization command is idempotent. It records a system audit entry when it adds
index data or backfills legacy records, then rebuilds affected dashboard snapshots and
clears their cache entries. Both development and production Docker Compose commands run
it automatically after `alembic upgrade head` and before starting the API.

Create an admin user and demo week data:

```bash
cd backend
python -m app.scripts.seed
```

`seed_database` is idempotent: re-running it will not duplicate the admin user or the demo `2026-W27` dashboard.

For production, initialize only the admin account without demo tickets:

```bash
cd backend
alembic upgrade head
python -m app.scripts.normalize_departments
python -m app.scripts.bootstrap_admin
```

`bootstrap_admin` is idempotent. It creates `ADMIN_USERNAME` if missing and ensures that user is an active admin. In production it will not reset an existing password unless `ADMIN_RESET_PASSWORD=true` is set.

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
| `GET` / `POST` / `PATCH` | `/api/admin/departments` | Canonical department index and aliases |
| `GET` | `/api/admin/import-template?format=xlsx` | Download import template |
| `POST` | `/api/admin/import-uploads` | Create or resume an upload session by SHA-256 and size |
| `PUT` | `/api/admin/import-uploads/{upload_id}/chunk` | Append one binary chunk at `Upload-Offset` |
| `POST` | `/api/admin/import-uploads/{upload_id}/complete` | Verify and process a complete upload as an NDJSON stream |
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

Import files must contain one ISO week only. Two formats are supported.

### Table Format

`.xlsx`, `.xlsm`, and `.csv` files can use the structured template with these Chinese column names:

| Column | Required | Notes |
| --- | --- | --- |
| `日期` | Yes | `YYYY-MM-DD` or Excel date |
| `科室` | Yes | Department name |
| `问题描述` | Yes | Ticket description |
| `区域` | No | Empty values become `—` |

When the LLM is not configured, valid rows are still parsed but marked `needs_review`; an editor must confirm `final_category` before publishing.

Department values are normalized through the active department index before category
classification. Exact aliases are deterministic; unmatched or ambiguous locations can only
be classified to an active canonical department, and low-confidence results require review.

The admin UI computes a SHA-256 fingerprint and uploads files in 1 MiB chunks. If the page is
refreshed, the network is interrupted, or the API container restarts, selecting the same file
again resumes at the server-confirmed offset. Incomplete sessions expire after 24 hours by
default. Docker deployments must persist `UPLOAD_DIR`; the production Compose file uses the
`upload-data` named volume.

### Plain Text Weekly Report Format

`.txt` and `.md` files can use the free-form weekly report style copied from the original work log:

```text
6.22 内二科电脑没网络，5口交换机坏，换新的。 大厅LED屏画面显示不正常，重启电源开关正常。
6.23 献血屋电脑没外网，排查后确认外网链路有问题。 骨二科电脑能启动，画面不显示，清洁内存解决。
```

Rules:

- Date markers use `6.22`, `6/22`, `6月22日`, etc.
- The year is inferred from the filename first, for example `weekly-2026.txt`; otherwise the current year is used.
- Rows are split by date section and sentence-like ticket boundaries.
- The department is inferred from the beginning of each ticket before device/problem keywords such as `电脑`, `打印机`, `标签机`, `LED屏`.
- If no department can be inferred, the row uses `未标明科室` and can be fixed in the admin review table.
- Numbered troubleshooting steps such as `1、... 2、... 3、...` are kept with the preceding ticket instead of becoming separate rows.

## Tests

```bash
cd backend
python -m pytest
```

Tests use an in-memory SQLite database with dependency overrides, so PostgreSQL and Redis do not need to be running for the test suite.
