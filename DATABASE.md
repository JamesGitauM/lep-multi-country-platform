# Database Schema

One schema, shared across all countries (see `ARCHITECTURE.md` for why).
`core/migrations/0001_initial.py` and `0002_...py` are the full migration
history; this document explains the *why* behind each constraint/index.

## ER diagram

```mermaid
erDiagram
    USER ||--o{ COUNTRY_MEMBERSHIP : "has"
    USER ||--o{ OPERATIONAL_RECORD : "created_by"
    COUNTRY ||--o{ COUNTRY_MEMBERSHIP : "scopes"
    COUNTRY ||--o{ PROGRAM : "owns"
    COUNTRY ||--o{ COUNTRY_CONFIGURATION : "configures"
    COUNTRY ||--o{ OPERATIONAL_RECORD : "scopes"
    PROGRAM ||--o{ OPERATIONAL_RECORD : "categorizes"

    COUNTRY {
        bigint id PK
        varchar name UK
        varchar code UK "CountryField, COUNTRIES_ONLY-restricted"
        bool is_active
        smallint sort_order
        datetime created_at
        datetime updated_at
    }

    COUNTRY_MEMBERSHIP {
        bigint id PK
        bigint user_id FK
        bigint country_id FK
        varchar role "COUNTRY_ADMIN | COUNTRY_OFFICER"
        bool is_active
        datetime created_at
        datetime updated_at
    }

    PROGRAM {
        bigint id PK
        bigint country_id FK
        varchar name
        text description
        bool is_active
        datetime created_at
        datetime updated_at
    }

    COUNTRY_CONFIGURATION {
        bigint id PK
        bigint country_id FK
        varchar key "slug"
        json value
        varchar description
        bool is_active
        datetime created_at
        datetime updated_at
    }

    OPERATIONAL_RECORD {
        bigint id PK
        bigint country_id FK
        bigint program_id FK
        varchar beneficiary_name
        varchar beneficiary_reference
        varchar district
        varchar status "DRAFT|PENDING|APPROVED|REJECTED|COMPLETED"
        date registration_date
        bigint created_by_id FK
        datetime created_at
        datetime updated_at
    }
```

`USER` is Django's built-in `auth.User` (see `TECHNICAL_DECISIONS.md` for why
this wasn't swapped for a custom user model).

## Table notes

### `Country` - the tenant root

- `name`, `code` both `unique=True` - either can identify a country
  unambiguously; `name` is human-facing, `code` is the API-facing identifier
  used elsewhere (e.g. display, not currently a lookup key in any URL - all
  FKs use the numeric `id`).
- `is_active` - soft-deactivation. Inactive countries disappear from
  dashboards/listings (`Country.objects.filter(is_active=True)` everywhere)
  without deleting their historical records (which would cascade-delete or
  orphan `Program`/`OperationalRecord` rows - see `on_delete` choices below).
- `sort_order` - explicit display ordering independent of `id`/`name`.
- **Indexes**: `(sort_order, name)` - matches `Meta.ordering`, so listing
  countries doesn't require a sort at query time; `(is_active,)` - every
  query filters on it.

### `CountryMembership` - the role/assignment table

- `UniqueConstraint(user, country)` - a user has **at most one role per
  country** (Administrator *or* Officer, not both simultaneously in the same
  country). A user can still hold memberships in multiple countries.
- `on_delete=CASCADE` on both FKs - if a user or country is actually deleted
  (not just deactivated), their membership rows are meaningless and should go
  with them.
- `is_active` - lets an administrator revoke access without losing the
  historical record that the assignment once existed (audit-friendlier than
  a hard delete).
- **Indexes**: `(country, role, is_active)` - the exact shape of the
  `can_access_operational_records`/`has_country_role` lookup
  (`filter(country=..., role=..., is_active=True)`); `(user, is_active)` -
  the shape of "what are this user's active memberships" (used by
  `UserListAPIView`, the browser dashboard).

### `Program` - country-scoped work categories

- `UniqueConstraint(country, name)` - program names only need to be unique
  *within* a country; "Relief" can exist in both Westeros and Essos as
  distinct rows.
- `on_delete=PROTECT` on `country` - deleting a country that still has
  programs is almost certainly a mistake; fail loudly instead of
  cascade-deleting every program (and transitively every
  `OperationalRecord`) silently.
- **Index**: `(country, is_active)` - the common "active programs for this
  country" query shape.

### `CountryConfiguration` - per-country settings, keyed and JSON-valued

- `UniqueConstraint(country, key)` - one value per key per country; `key` is
  a `SlugField` so it's a stable, URL/identifier-safe string
  (`"max_district_length"`, `"requires_approval_workflow"`, etc.).
- `value` is a `JSONField` deliberately, not a typed column - see
  `TECHNICAL_DECISIONS.md` on why this stays schema-flexible rather than a
  fully normalized settings table.
- `on_delete=CASCADE` on `country` - configuration has no meaning without its
  country.

### `OperationalRecord` - the beneficiary/operational data

- `UniqueConstraint(country, beneficiary_reference)` - a beneficiary
  reference is unique **per country**, not globally. Verified directly in
  `core.tests.OperationalRecordAccessTests`: the same reference string is
  rejected as a duplicate within one country (`IntegrityError`) but accepted
  when it appears in two different countries.
- `on_delete=PROTECT` on both `country` and `program` - records are the
  "real" business data; deleting a country/program that still has records
  attached should fail loudly rather than silently cascading away beneficiary
  history.
- `on_delete=PROTECT` on `created_by` - same reasoning: don't let deleting a
  user silently delete the records they created. (A deactivated/deleted staff
  account is handled by Django's own `is_active` on `auth.User`, not by
  touching their historical records.)
- **Indexes**: `(country, status)` - status-filtered listings per country
  (also what `country_dashboard()`'s status breakdown groups by);
  `(country, registration_date)` - supports `Meta.ordering =
  ["-registration_date", "-created_at"]` and any future date-range
  filtering; `(program, status)` - program-level status rollups.
- `status` uses `TextChoices` (`DRAFT/PENDING/APPROVED/REJECTED/COMPLETED`)
  rather than a free-text field or a separate `Status` lookup table - fixed,
  small, known set of values; a `TextChoices` gets validation and a
  human-readable label without an extra join.

## Data integrity: enforced where, and why

Two layers, deliberately overlapping rather than relying on one:

1. **Database constraints** (`UniqueConstraint`, `on_delete=PROTECT`) are the
   backstop that holds even if application code has a bug - e.g. nothing
   *can* insert a duplicate `(country, beneficiary_reference)` pair, full
   stop, regardless of which code path tried.
2. **Serializer validation** (`OperationalRecordSerializer.validate()`
   checking `program.country_id == country.id`) exists because Django does
   **not** call `full_clean()` on `save()` - a model-level `clean()` method
   alone would silently not run for ORM `.create()`/`.save()` calls or DRF
   serializer saves unless something explicitly calls `full_clean()`. Putting
   this check in the serializer's `validate()` guarantees it runs on every
   API write.

## Migrations across environments

Standard Django flow, nothing bespoke: `python manage.py makemigrations` to
generate, `python manage.py migrate` to apply. Locally this targets SQLite by
default (zero-config); setting `DATABASE_URL` (see `README.md`) points the
same migrations at PostgreSQL (via `docker-compose.yml` locally, or a managed
Postgres instance in a real deployment) without any migration-file changes -
Django's migration framework is database-agnostic for everything used here
(no raw SQL, no Postgres-only field types). In a real deployment, `migrate`
would run as a release step before the new application version starts
serving traffic, against the single shared database described in
`ARCHITECTURE.md`.
