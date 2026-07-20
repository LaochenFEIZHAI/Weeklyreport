# Production Deployment

This guide describes the Docker Compose production path for Weeklyreport.

## Architecture

Production uses one public entrypoint:

- `web`: Nginx serves the built React app and reverse-proxies `/api/*` to the backend.
- `api`: FastAPI app. It runs `alembic upgrade head` before starting Uvicorn.
- `db`: PostgreSQL 16 with a persistent named volume.
- `redis`: Redis 7 with append-only persistence.
- `upload-data`: persistent temporary chunks for resumable report uploads.
- `bootstrap-admin`: one-shot tools profile used to create or repair the first admin account.

The browser should talk to the `web` origin only. The frontend production build uses `VITE_API_BASE_URL=/`, so admin cookies and public API calls stay same-origin.

## GitHub Image Delivery

The recommended deployment path uses GitHub Actions and GitHub Container Registry (GHCR). It replaces copied `delivery/` directories and production-host builds with immutable, prebuilt images.

`.github/workflows/publish-images.yml` runs on every push to `master` and on every `v*` tag. It verifies the frontend, backend, and browser workflow before publishing multi-platform images:

- `ghcr.io/laochenfeizhai/weeklyreport-web:latest`
- `ghcr.io/laochenfeizhai/weeklyreport-api:latest`
- `sha-<short-commit>` for an exact commit
- `v*` for a stable release tag

A `v*` tag also creates a GitHub Release with generated release notes. The `latest` channel is convenient for routine internal updates; a `v*` tag is recommended when a deployment must be reproducible or easy to roll back.

GHCR packages may be private even when the source repository is public. Either make both packages public in GitHub Packages or authenticate the production host once with a Personal Access Token that has `read:packages`:

```bash
docker login ghcr.io -u <github-username>
```

Paste the token at the password prompt. Do not store that token in `.env.production` or commit it.

## First Deploy

From the repository root:

```bash
cp .env.production.example .env.production
```

Edit `.env.production` before starting. At minimum set:

```text
WEB_PORT=8080
FRONTEND_ORIGIN=http://your-host-or-domain:8080
POSTGRES_PASSWORD=<long random password>
JWT_SECRET=<long random secret>
ADMIN_USERNAME=admin
ADMIN_PASSWORD=<temporary admin password>
MAX_UPLOAD_SIZE=104857600
UPLOAD_SESSION_TTL_HOURS=24
```

Values are read without interpolation. For an unquoted entry, all text after the first `=` is literal. Passwords, JWT secrets, and API keys may contain `$`, `%`, `@`, `#`, spaces, and additional `=` characters without escaping. Matching outer single or double quotes may be used and are removed; inline comments are not supported because `#` may be part of a secret.

Do not run production commands with `docker compose --env-file .env.production`. Compose interpolates `$NAME` in dotenv values and can silently truncate a secret when that name is unset. Use `scripts/update-production.sh` for updates and `scripts/production-compose.sh` for all other Compose operations. Both scripts load the file without evaluation or variable interpolation.

Then pull the verified images and start:

```bash
./scripts/update-production.sh
```

Create the first admin user:

```bash
./scripts/production-compose.sh --profile tools run --rm bootstrap-admin
```

Open:

- Public dashboard: `http://your-host-or-domain:8080/`
- Admin login: `http://your-host-or-domain:8080/admin/login`

After the first login, change the admin password through user management or rotate it with the reset procedure below.

## HTTPS And Cookies

If the service is exposed through HTTPS, set:

```text
FRONTEND_ORIGIN=https://your-domain
SESSION_COOKIE_SECURE=true
```

Keep `SESSION_COOKIE_SECURE=false` only for local HTTP or an internal HTTP-only deployment. When a reverse proxy such as Caddy, Nginx, or a cloud load balancer terminates TLS, keep this app behind that proxy and expose only the HTTPS origin to users.

## Admin Password Reset

To reset the configured admin user's password, update `.env.production`:

```text
ADMIN_USERNAME=admin
ADMIN_PASSWORD=<new temporary password>
ADMIN_RESET_PASSWORD=true
```

Run:

```bash
./scripts/production-compose.sh --profile tools run --rm bootstrap-admin
```

Set `ADMIN_RESET_PASSWORD=false` again after the reset.

## PostgreSQL Password Rotation

`POSTGRES_PASSWORD` is applied automatically only when PostgreSQL initializes a
new data volume. Changing it in `.env.production` does not update the database
role stored in an existing volume. If the API log reports `password
authentication failed`, keep the volume, update `.env.production`, and run:

```bash
./scripts/production-compose.sh exec -T db \
  sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d postgres' \
  < deploy/postgres/sync-password.sql

./scripts/production-compose.sh up -d api web
```

The SQL helper reads the new password from the database container environment;
the password is not embedded in the command or printed to the terminal. This
operation preserves the existing PostgreSQL volume and business data.

## LLM Classification

The importer works without an LLM key: rows are parsed and marked for manual review. To enable automatic classification, set:

```text
LLM_BASE_URL=https://api.openai.com/v1
LLM_API_KEY=<api key>
LLM_MODEL=gpt-4o-mini
LLM_CONFIDENCE_THRESHOLD=0.75
```

The endpoint must be OpenAI-compatible and support `POST /chat/completions` with JSON responses.

## Operations

Check service health:

```bash
./scripts/production-compose.sh ps
curl -f http://localhost:${WEB_PORT:-8080}/healthz
```

View logs:

```bash
./scripts/production-compose.sh logs -f api
./scripts/production-compose.sh logs -f web
```

Apply new code:

```bash
./scripts/update-production.sh
```

The script performs a fast-forward-only `git pull`, validates the Compose configuration, pulls only the application images, starts the stack without building, runs the API startup migrations, and waits for the health checks. If startup fails it prints the current service state and recent API/web logs.

Deploy a stable tag, exact commit image, or previous release without editing the environment file:

```bash
./scripts/update-production.sh v2026.07.14.1
./scripts/update-production.sh sha-d8d6470
```

For routine `latest` updates, wait until the GitHub workflow is green before running the update script. A failed workflow never overwrites the deployable image tag.

To skip the repository pull when testing a local Compose change:

```bash
SKIP_GIT_PULL=true ./scripts/update-production.sh
```

The old local-build path remains available as an emergency fallback:

```bash
./scripts/production-compose.sh up -d --build
```

The API container runs migrations on startup. For a manual migration check:

```bash
./scripts/production-compose.sh exec api alembic current
```

## Backup And Restore

Back up PostgreSQL:

```bash
./scripts/production-compose.sh exec -T db \
  sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' \
  > weeklyreport-$(date +%Y%m%d-%H%M%S).sql
```

Restore into an empty database:

```bash
./scripts/production-compose.sh exec -T db \
  sh -c 'psql -U "$POSTGRES_USER" "$POSTGRES_DB"' \
  < weeklyreport-backup.sql
```

Redis is used as a cache for dashboard payloads. PostgreSQL is the source of truth.

Incomplete uploads are stored in the `upload-data` Docker volume. Include that volume in host
or volume-level backups when users may need to resume an upload after infrastructure recovery.
Sessions older than `UPLOAD_SESSION_TTL_HOURS` are removed when a new upload begins. Do not run
`docker compose down -v` during an upgrade because it deletes both business data and resumable
upload state.

## Production Checklist

- `.env.production` is not committed.
- The GitHub image workflow is green for the selected version.
- The production host can pull both GHCR images.
- `POSTGRES_PASSWORD`, `JWT_SECRET`, and `ADMIN_PASSWORD` are changed from examples.
- `FRONTEND_ORIGIN` exactly matches the browser origin.
- `SESSION_COOKIE_SECURE=true` when users access the app over HTTPS.
- The first admin user has been bootstrapped.
- Public dashboard and `/admin/login` both load through the web entrypoint.
- Backups are scheduled for the PostgreSQL volume.
- The `upload-data` volume remains attached across API rebuilds and restarts.

## Local Verification

Before deployment, run:

```bash
npm run build
npm run test:backend
npm run test:e2e
```

`npm run test:e2e` starts a temporary SQLite backend and a Vite frontend on isolated ports. It does not use the production database.
