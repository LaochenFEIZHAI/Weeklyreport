# OpenCode Backend Integration

This document gives OpenCode or another coding agent enough context to operate against the Weeklyreport backend without reading the whole codebase.

## Local Service Contract

Start the backend from `backend/`:

```bash
cp .env.example .env
docker compose up -d db redis

python -m pip install -e ".[dev]"
alembic upgrade head
python -m app.scripts.seed
uvicorn app.main:app --reload
```

Base URL: `http://localhost:8000`

Seeded admin credentials come from `ADMIN_USERNAME` and `ADMIN_PASSWORD`. In the checked-in example they are `admin` and `change-me`, but local `.env` values win.

## Auth Flow

Admin routes are cookie-authenticated.

1. `POST /api/admin/auth/login`

```json
{
  "username": "admin",
  "password": "change-me"
}
```

2. Reuse the returned `weeklyreport_session` cookie for later `/api/admin/*` requests.
3. `POST /api/admin/auth/logout` clears the cookie.

Public routes do not require authentication.

## Dashboard Read Flow

Fetch available weeks:

```http
GET /api/public/weeks
```

Fetch the active dashboard for a week:

```http
GET /api/public/dashboard?weekKey=2026-W27
```

The dashboard payload is shaped for the existing React charts:

```json
{
  "week": {
    "key": "2026-W27",
    "range": "6.29 - 7.5",
    "total": 32,
    "hasData": true,
    "dates": [{"iso": "2026-06-29", "label": "6.29", "hasData": true}]
  },
  "categories": [{"name": "打印机故障与维护", "count": 20}],
  "charts": {
    "categoryPie": [{"category": "打印机故障与维护", "count": 20}],
    "dateBar": [{"dateISO": "2026-06-29", "dateLabel": "6.29", "total": 3, "categories": {}}],
    "deptBar": [{"dept": "骨一科", "total": 2, "categories": {}, "areas": []}]
  },
  "tickets": []
}
```

## Import And Publish Flow

Download a template when generating files:

```http
GET /api/admin/import-template?format=xlsx
```

Upload a CSV or Excel file:

```http
POST /api/admin/imports
Content-Type: multipart/form-data

file=@weekly.csv
```

Required column names are `日期`, `科室`, and `问题描述`; optional column `区域` may be blank. A file must contain exactly one ISO week. The API returns parsed rows with `validation_status`, model classification, and editable `final_category`.

The preferred browser flow uses resumable upload sessions. Compute the file SHA-256, then create
or resume a session:

```http
POST /api/admin/import-uploads
Content-Type: application/json

{"filename":"weekly.csv","file_sha256":"<64 lowercase hex>","total_size":12345}
```

Upload binary chunks at the authoritative offset returned by the server:

```http
PUT /api/admin/import-uploads/{upload_id}/chunk
Content-Type: application/octet-stream
Upload-Offset: 0
```

A `409` offset response includes `detail.expected_offset`; continue from that byte. When
`uploaded_size == total_size`, start verification and import processing:

```http
POST /api/admin/import-uploads/{upload_id}/complete
Accept: application/x-ndjson
```

The completion response emits the same progress and terminal events documented below. Repeating
the create request with the same user, SHA-256, and size resumes an incomplete upload or reuses
its completed batch. Incomplete sessions expire after 24 hours by default.

For legacy clients, the single-request streaming-compatible endpoint remains available:

```http
POST /api/admin/imports/stream
Content-Type: multipart/form-data
Accept: application/x-ndjson

file=@weekly.csv
```

The response is newline-delimited JSON. It emits `progress` events for `validating`,
`parsing`, `classifying`, and `saving`, followed by one `complete` event containing the
same batch payload returned by `POST /api/admin/imports`. A validation or processing
failure produces a terminal `error` event. Browser upload bytes are reported separately
through `XMLHttpRequest.upload.onprogress`.

List recent import batches when resuming work:

```http
GET /api/admin/imports?weekKey=2026-W27&status=draft
```

Administrators and editors may delete an unneeded draft batch and its imported rows:

```http
DELETE /api/admin/imports/{batch_id}
```

Only a batch whose status is `draft` can be deleted. Published or failed batches are
retained, and every successful deletion is written to the audit log.

Patch rows before publish:

```http
PATCH /api/admin/imports/{batch_id}/rows
Content-Type: application/json

{
  "rows": [
    {
      "id": 1,
      "ticket_date": "2026-06-29",
      "dept": "骨一科",
      "area": "—",
      "desc": "共享打印机打印不了，删除驱动重新配置共享",
      "final_category": "打印机故障与维护"
    }
  ]
}
```

Publish only when every row is `valid` and has a `final_category`:

```http
POST /api/admin/imports/{batch_id}/publish
```

Publishing archives the previous active version for the same `weekKey`, writes immutable `tickets`, persists a `dashboard_snapshots` payload, and clears dashboard week cache.

## LLM Classification

The backend calls an OpenAI-compatible chat completions endpoint when both `LLM_BASE_URL` and `LLM_API_KEY` are configured. The request asks for JSON with:

```json
{
  "category": "候选分类之一",
  "confidence": 0.95,
  "reason": "一句简短中文理由"
}
```

Allowed categories:

- `打印机故障与维护`
- `电脑硬件维修`
- `网络故障`
- `软件与系统故障`
- `设备调配与厂商质保`

If the LLM is unavailable or returns confidence below `LLM_CONFIDENCE_THRESHOLD`, rows stay in `needs_review` and must be fixed through the patch endpoint.

## Agent Guardrails

- Always run `alembic upgrade head` before seed or API tests against a new PostgreSQL database.
- Do not insert directly into `tickets` unless also creating a `week_versions` row and refreshing `dashboard_snapshots`.
- Prefer API upload and publish for realistic end-to-end checks.
- Keep cookies enabled when testing admin routes.
- Run `python -m pytest` from `backend/` after backend changes.
