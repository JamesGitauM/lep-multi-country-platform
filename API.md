# API Documentation

Base path: `/api/v1/`. Interactive docs: `GET /api/docs/` (Swagger UI,
`drf-spectacular`); raw schema: `GET /api/schema/`. A ready-to-import Insomnia
collection with every endpoint below (pre-filled with a short-lived demo JWT)
is at `insomnia_collection.json`.

## Authentication

JWT (`djangorestframework-simplejwt`). Session auth also works (useful for
browsing `/api/docs/` while logged in through the Bootstrap UI), but JWT is
the primary mechanism for API clients.

| Endpoint | Method | Body | Notes |
|---|---|---|---|
| `/api/v1/token/` | POST | `{"username", "password"}` | Returns `{"access", "refresh"}`. Unauthenticated. |
| `/api/v1/token/refresh/` | POST | `{"refresh"}` | Returns a new `{"access"}`. Unauthenticated. |

Send the access token as `Authorization: Bearer <access>` on every other
request. Access tokens last **50 minutes**
(`SIMPLE_JWT.ACCESS_TOKEN_LIFETIME`); refresh tokens last SimpleJWT's default
of 1 day.

```bash
curl -X POST http://127.0.0.1:8000/api/v1/token/ \
  -H "Content-Type: application/json" \
  -d '{"username":"<your-username>","password":"<your-password>"}'
# -> {"refresh": "...", "access": "..."}

curl http://127.0.0.1:8000/api/v1/countries/ \
  -H "Authorization: Bearer <access>"
```

## Response envelope

Every response from every endpoint below (including errors) shares one of
three shapes, produced by `core.exceptions.custom_exception_handler`,
`core.exceptions.success_response`, and `core.pagination.DefaultPaginator` /
`paginate_and_respond`:

**Single-object success** (detail, dashboards, create):
```json
{ "status": "success", "message": "Success", "data": { "...": "..." } }
```

**Paginated list success** - the paginator's envelope is nested under `data`:
```json
{
  "status": "success",
  "message": "Countries fetched successfully.",
  "data": {
    "items": [ { "...": "..." } ],
    "current_page": 1,
    "items_per_page": 20,
    "total_pages": 1,
    "total_items": 1,
    "prev_page_url": null,
    "next_page_url": null,
    "sort_by": "id",
    "sort_direction": "desc",
    "search_query": ""
  }
}
```

**Error**:
```json
{ "status": "error", "code": "FORBIDDEN", "message": "Country access denied." }
```
A 400 validation error additionally carries an `"errors"` object of
field → messages:
```json
{
  "status": "error",
  "code": "BAD_REQUEST",
  "message": "Invalid request",
  "errors": { "program": ["Program must belong to selected country."] }
}
```

| `code` | HTTP status | When |
|---|---|---|
| `UNAUTHORIZED` | 401 | No/invalid credentials |
| `AUTHENTICATION_FAILED` | 401 | JWT invalid/expired (SimpleJWT-specific) |
| `FORBIDDEN` | 403 | Authenticated, but not authorized for this country/role |
| `NOT_FOUND` | 404 | No matching object (or an inactive one - see below) |
| `BAD_REQUEST` | 400 | Serializer validation failed |
| `RATE_LIMIT_EXCEEDED` | 429 | Throttle exceeded (see below); includes `wait_time` in seconds |
| `INTERNAL_SERVER_ERROR` | 500 | Unhandled server error |
| `ERROR` | other | Fallback for any other DRF exception (e.g. 405) |

Note: a country/record that exists but is `is_active=False`, or a country the
caller has no membership in, both come back as `NOT_FOUND`/`FORBIDDEN`
respectively - never a 200 with partial/null data, and never a stack trace or
other internal detail in the message.

## Pagination

`?page=` (default 1) and `?page_size=` (default 20, max 100) on every list
endpoint. `sort_by`/`sort_dir`/`search` query params are echoed back in the
envelope for client convenience but are not yet wired to actual
sort/search behavior on every endpoint - see `TECHNICAL_DECISIONS.md` for
what's left for `records`' `?country=`/`?status=` filters vs. a full
`django-filter` `FilterSet`.

## Rate limiting

Global DRF throttles (`DEFAULT_THROTTLE_RATES` in `settings.py`):

| Scope | Rate |
|---|---|
| Anonymous | 30/min |
| Authenticated user | 120/min |

Exceeding the limit returns `429` with `{"status": "error", "code":
"RATE_LIMIT_EXCEEDED", "message": "Too many requests. Try again in N
seconds.", "wait_time": N}`.

## Endpoints

### `GET /api/v1/countries/` - list countries

Returns active countries the caller may see: all of them for an LEP
Administrator, otherwise only countries with an active `CountryMembership`.

```json
{
  "status": "success",
  "message": "Countries fetched successfully.",
  "data": {
    "items": [{"id": 1, "name": "Westeros", "code": "XA", "is_active": true}],
    "current_page": 1, "items_per_page": 20, "total_pages": 1,
    "total_items": 1, "prev_page_url": null, "next_page_url": null,
    "sort_by": "id", "sort_direction": "desc", "search_query": ""
  }
}
```

### `GET /api/v1/countries/{id}/` - country detail

200 + the country if the caller has access; **403** (`FORBIDDEN`) if they
don't (even if the id is valid and simply belongs to a country they aren't
a member of); **404** (`NOT_FOUND`) if no active country with that id exists
at all.

```json
{ "status": "success", "message": "Success",
  "data": {"id": 1, "name": "Westeros", "code": "XA", "is_active": true} }
```

### `GET /api/v1/dashboard/` - central (consolidated) dashboard

**LEP Administrator only** - 403 for anyone else, regardless of their country
memberships.

```json
{
  "status": "success", "message": "Success",
  "data": {
    "total_countries": 3, "total_records": 42,
    "countries": [
      {"country_id": 1, "country__name": "Essos", "total": 10},
      {"country_id": 2, "country__name": "Ulthos", "total": 12},
      {"country_id": 3, "country__name": "Westeros", "total": 20}
    ]
  }
}
```

### `GET /api/v1/countries/{id}/dashboard/` - single-country dashboard

200 for LEP Administrators or members of that country; 403 otherwise; 404 for
a nonexistent/inactive country.

```json
{
  "status": "success", "message": "Success",
  "data": {
    "country": {"id": 1, "name": "Westeros", "code": "XA"},
    "total_records": 20,
    "status_counts": {"PENDING": 12, "APPROVED": 8}
  }
}
```

### `GET /api/v1/records/` - list operational records

Scoped the same way as countries (all records for an LEP Administrator,
otherwise only records in countries the caller belongs to). Optional query
filters: `?country=<id>`, `?status=<DRAFT|PENDING|APPROVED|REJECTED|COMPLETED>`.
Paginated like every other list endpoint.

### `POST /api/v1/records/` - create an operational record

```json
{
  "country": 1,
  "program": 2,
  "beneficiary_name": "Jon Snow",
  "beneficiary_reference": "REF-001",
  "district": "North",
  "registration_date": "2026-01-01"
}
```

- `created_by` is **never** taken from the request body - the server always
  sets it to the authenticated user, even if the client supplies a different
  value (that value is silently ignored; it's a read-only serializer field).
- `program` must belong to `country`, or the request fails with 400
  (`errors.program`).
- The caller must hold an active `Country Administrator` or `Country Officer`
  membership in `country` (or be an LEP Administrator) - otherwise 403, even
  though the payload itself may be perfectly valid. This is checked
  independently of the list-scoping above, so swapping `country` in the
  request body cannot be used to create records in a country the caller has
  no access to.
- `(country, beneficiary_reference)` must be unique - a duplicate reference
  *within the same country* is rejected at the database level
  (`IntegrityError` → surfaces as a 400 in normal request handling); the same
  reference *is* allowed to repeat across different countries (see
  `DATABASE.md`).

Success: `201` with the created record wrapped in the standard success
envelope (`message: "Record created successfully."`).

### `GET /api/v1/users/` - list users

Scoped the same way: all users for an LEP Administrator, otherwise only users
who share an active `CountryMembership` with the caller in one of their
countries.

## Error examples

```json
// 401 - no/invalid token
{ "status": "error", "code": "UNAUTHORIZED", "message": "Authentication credentials were not provided." }

// 403 - valid token, wrong country
{ "status": "error", "code": "FORBIDDEN", "message": "Country access denied." }

// 404 - no such country
{ "status": "error", "code": "NOT_FOUND", "message": "No Country matches the given query." }

// 400 - program/country mismatch
{ "status": "error", "code": "BAD_REQUEST", "message": "Invalid request",
  "errors": { "program": ["Program must belong to selected country."] } }

// 429 - throttled
{ "status": "error", "code": "RATE_LIMIT_EXCEEDED",
  "message": "Too many requests. Try again in 42 seconds.", "wait_time": 42 }
```

## Non-API endpoints

- `GET /health/` - unauthenticated, plain `{"status": "ok"}` (not wrapped in
  the standard envelope; this predates the standardization work and is kept
  as a simple health probe).
- `GET /` - the Bootstrap dashboard (session auth, not part of the JSON API).
