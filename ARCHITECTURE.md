# Architecture

## Overview

LEP operates across three countries (Westeros, Essos, Ulthos — fictional, per the
assessment brief) from a single Django project (`ve_platform/`) containing one app
(`core/`). There is **one shared database and one deployed application**; multi-tenancy
is implemented as row-level isolation scoped by a `Country` foreign key, not as
separate databases, schemas, or deployments per country.

```mermaid
flowchart TB
    subgraph Clients
        Browser["Browser (session auth)"]
        APIClient["API client / Insomnia (JWT)"]
    end

    subgraph Django["Django project (ve_platform)"]
        direction TB
        WebViews["core.views — dashboard, health\n(session auth, @login_required)"]
        APIViews["core.api_views — countries, dashboard,\nrecords, users (DRF, JWT/session)"]
        Perms["core.permissions — is_lep_administrator,\nhas_country_access, has_country_role"]
        Services["core.services.dashboard —\ncentral_dashboard(), country_dashboard()"]
        Exc["core.exceptions — custom_exception_handler"]
        Pag["core.pagination — DefaultPaginator"]
    end

    DB[("PostgreSQL / SQLite\nCountry, CountryMembership, Program,\nCountryConfiguration, OperationalRecord")]

    Browser --> WebViews
    APIClient --> APIViews
    WebViews --> Perms
    APIViews --> Perms
    WebViews --> Services
    APIViews --> Services
    APIViews --> Exc
    APIViews --> Pag
    Perms --> DB
    Services --> DB
```

## Multi-tenancy model

**Tenant root — `Country`.** Every country-scoped model carries a `country`
foreign key (directly, or transitively through `program`). `Country.code` is a
`django_countries.fields.CountryField` restricted via `COUNTRIES_ONLY` (see
`TECHNICAL_DECISIONS.md`) to exactly Westeros/Essos/Ulthos, using ISO's
user-assigned code space (`XA`/`XE`/`XU`) since these are fictional countries,
not real ones.

**Role/assignment — `CountryMembership`.** A user's relationship to a country is
an explicit row (`user`, `country`, `role`, `is_active`), not a flag on the user
model:

- **LEP Administrator** — not a `CountryMembership` row at all. It's Django's
  built-in `Group` named `"LEP Administrator"`. An LEP Admin's authority is global
  by construction — they aren't "a member of every country," they bypass
  per-country checks entirely. See `core.permissions.is_lep_administrator()`.
- **Country Administrator** / **Country Officer** — `CountryMembership.Role`
  choices, scoped to one `(user, country)` pair (enforced by a unique
  constraint — a user can hold at most one role per country, but can hold
  memberships in multiple countries, or none).

**Isolation enforcement.** Every DRF view's `get_queryset()` filters by the
caller's active memberships unless `is_lep_administrator()` is true
(`core.api_views`). This is **defense applied at the queryset level**, not at
the serializer or template level — a `CountryOfficer` for Westeros literally
cannot construct a queryset, URL, or request body that returns or mutates
Essos data; `core.permissions.has_country_access()` /
`can_access_operational_records()` re-check on every detail/write action too,
so changing an id in a URL or request body is independently rejected even if
the list-scoping were ever bypassed. This is exercised directly in
`core.tests` (`CountryAccessTests`, `OperationalRecordAccessTests`) and was
re-verified live over HTTP (JWT, real IDs, URL- and body-level id swaps —
see the Insomnia collection).

**Why shared-schema instead of schema-per-country or database-per-country?**
See `TECHNICAL_DECISIONS.md` §"Multi-tenancy strategy" for the full trade-off
analysis. In short: three countries, a shared central dashboard that must join
across all of them, and a two-day assessment window all favor one schema with
row-level scoping over the operational overhead of per-tenant schemas/DBs.

## Country-specific customization

Countries are expected to need different workflows and configuration without
forking code per country. Two mechanisms:

1. **`Program`** — each country defines its own programs (country-scoped,
   unique per `(country, name)`). `OperationalRecord.program` must belong to
   `OperationalRecord.country` — enforced in `OperationalRecordSerializer.validate()`
   at the API layer (Django doesn't call `full_clean()` on `save()`, so this
   can't be left to the model layer alone).
2. **`CountryConfiguration`** — a `(country, key) → JSON value` store (unique per
   key per country) for configuration that varies by country without a schema
   change: workflow toggles, custom field definitions, status-transition rules,
   whatever a given country needs. Nothing currently *interprets* this JSON
   (no workflow engine was built — see `TECHNICAL_DECISIONS.md` and the "what
   would you improve" reflection); it exists as the extension point a shared
   service would read from, so a genuinely different country workflow is a
   data row, not a new code path.

## Central aggregation

`core.services.dashboard` is the single source of truth for both dashboards —
`core.views.dashboard` (the browser page) and the API's
`CentralDashboardAPIView` / `CountryDashboardAPIView` all call into it rather
than each re-deriving aggregates:

- `central_dashboard()` — active-country count, total record count, and a
  per-country record count, across **all** active countries. LEP-Admin-only.
- `country_dashboard(country)` — one country's record count and a
  status-code breakdown. Available to any user with access to that country.

Both are plain Django ORM aggregation (`Count`, `.values().annotate()`) against
`OperationalRecord` — there is no caching, pre-aggregation, or materialized
view. That's a deliberate simplification for this assessment's scale; see
`TECHNICAL_DECISIONS.md` for what changes at real scale.

## Request flow

Two parallel entry points share the same permission helpers and services:

- **Browser**: Django session auth (`django.contrib.auth`) → `core.urls` →
  `core.views.dashboard` (`@login_required`) → branches on
  `is_lep_administrator()` → renders `core/dashboard.html` or
  `core/country_dashboard.html`.
- **API**: JWT (`djangorestframework-simplejwt`) or session auth → `core.api_urls`
  (mounted at `/api/v1/`) → `core.api_views.*` → `core.permissions.*` for
  authorization → `core.pagination.paginate_and_respond()` /
  `core.exceptions.success_response()` for the response envelope.

Every DRF response — success or error — is funneled through
`core.exceptions.custom_exception_handler` and (for lists)
`core.pagination.DefaultPaginator`, so API consumers see one consistent shape
regardless of which endpoint they call. See `API.md` for the exact envelope.

## Deployment and maintenance across countries

The assessment asks how deployment/maintenance would be approached across
Westeros, Essos, and Ulthos given they may have different infrastructure,
regulatory, or operational needs. Given the shared-schema design:

- **One deployment, one database, three tenants.** All three countries run
  the same application version against the same database; there is no
  per-country deployment to keep in sync. A bug fix or feature ships to
  everyone simultaneously, which is a strength (no drift between country
  deployments) and a risk (no per-country blast-radius containment) —
  discussed in `TECHNICAL_DECISIONS.md`.
- **Regulatory divergence** (e.g. a country requiring in-country data
  residency) is the scenario this architecture handles worst — it would force
  a move toward database-per-country or a sharding strategy, which is why
  that trade-off is flagged explicitly rather than dismissed in
  `TECHNICAL_DECISIONS.md`.
- **Operational divergence** (different workflows, different fields) is
  handled by `CountryConfiguration` plus country-scoped `Program` rows,
  without forking the codebase.
- **Migrations** run once, against the single shared database, via the
  normal Django migration flow (`python manage.py migrate`) — see
  `DATABASE.md` for how schema changes are expected to move through
  environments.
