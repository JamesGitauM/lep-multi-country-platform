# Technical Decisions

Each section: the decision, the alternatives considered, and why the
alternative lost. Dated commits in the git history correspond to most of
these — this file is the "why," the commits are the "what."

## Multi-tenancy strategy: shared schema with row-level scoping

**Chosen:** one database, one schema, every country-scoped table carries a
`country` foreign key; access control is enforced in `get_queryset()` and in
`core.permissions` on every read and write.

**Alternatives considered:**
- *Database-per-country* — strongest isolation (a bug can't leak across
  tenants even in principle), and the natural answer if a country ever needs
  genuine data residency. Rejected for now: three migrations to keep in sync,
  three connections to manage, and a central dashboard that now has to
  query three databases and merge in application code instead of one `GROUP
  BY`. Disproportionate for three known, fixed tenants in a two-day assessment.
- *Schema-per-country (same Postgres instance)* — a middle ground (e.g.
  `django-tenant-schemas`/`django-tenants`). Still means N schemas to migrate
  and a routing layer to pick the right schema per request. More
  infrastructure than three fixed, never-isolated-by-law countries justify
  right now.
- *Shared schema, chosen* — one migration path, one connection, the central
  dashboard is a single query across all countries. The cost is that
  isolation is **only as strong as every query path remembering to filter by
  country** — there is no database-level backstop (e.g. Postgres row-level
  security) if a future endpoint forgets to scope its queryset. That's the
  biggest architectural risk in this implementation (see the "risks"
  reflection below), and it's the first thing that should change if a real
  regulatory requirement for data residency ever showed up.

## Role model: Django `Group` for LEP Administrator, `CountryMembership` rows for the rest

**Chosen:** `LEP Administrator` is a global Django `Group`; `Country
Administrator` and `Country Officer` are `CountryMembership(user, country,
role)` rows, unique per `(user, country)`.

**Alternatives considered:**
- *A single `role` field on the user model* — simplest, but can't express
  "Officer in Westeros, Administrator in Essos" for the same person, and
  conflates "what a user can do" with "where." Rejected.
- *A custom `AUTH_USER_MODEL`* with role/country fields baked in — the
  "textbook" answer, but migrations had already been run against the starter's
  default `django.contrib.auth.models.User` by the time this was designed;
  swapping `AUTH_USER_MODEL` after the fact means a destructive migration
  reset. Not worth it for three roles. `CountryMembership` as a profile-style
  side table gets the same expressiveness without touching `auth.User`.
- *`CountryMembership` for LEP Administrator too* (a membership row with no
  country, or a membership in every country) — rejected because it misrepresents
  the role: an LEP Administrator's authority isn't "assigned to all three
  countries," it's global and would still apply to a fourth country added
  tomorrow without a data migration. A `Group` models "global capability"
  correctly; `CountryMembership` models "scoped-to-one-country capability."
  Mixing the two would make `has_country_access()` more convoluted for no
  benefit — `is_lep_administrator()` is checked first, everywhere.

## Country customization: `Program` + `CountryConfiguration` (JSON), not per-country code

**Chosen:** a country-scoped `Program` table, plus a generic
`CountryConfiguration(country, key) → JSONField` store.

**Alternatives considered:**
- *Country-specific Django apps/subclasses* (e.g. `westeros/`, `essos/` apps
  overriding shared views) — maximally flexible, but reintroduces the
  code-duplication problem the assessment explicitly warns against, and means
  a new country requires a code change and deploy, not a data change.
  Rejected.
- *A rigid, fully-normalized settings table per concern* (e.g. a
  `WorkflowRule` model, a `FieldDefinition` model, ...) — more "correct"
  relationally, but over-engineered for an assessment where no concrete
  per-country workflow difference was specified. `CountryConfiguration`'s
  JSON value is intentionally the least-committal extension point: it can
  hold whatever a real country turns out to need, without a schema
  migration, and without pretending to have designed a workflow engine that
  doesn't exist yet. The honest trade-off: nothing in this codebase
  *interprets* that JSON today — see "what I'd improve."

## `django-countries` restricted to a custom list, not the real ISO list

**Chosen:** `Country.code` is a `django_countries.fields.CountryField`, but
`COUNTRIES_ONLY` in `settings.py` restricts it to exactly `XA`→Westeros,
`XE`→Essos, `XU`→Ulthos — the ISO 3166-1 **user-assigned** code space
(`AA`, `QM`–`QZ`, `XA`–`XZ`, `ZZ`), which exists precisely for fictional/custom
entities like this.

**Alternatives considered:**
- *Plain `CharField` for the code* — simpler, and genuinely defensible (this
  was the first implementation). Replaced with `CountryField` on request, to
  get validated choices and a proper widget "for free" rather than
  hand-rolling choice validation.
- *Real-world placeholder codes* (e.g. `KE`/`GH`/`NG` for Westeros/Essos/Ulthos,
  as a later implementation note suggested) — rejected: those codes are real
  countries, so reusing them for fictional ones is actively misleading data,
  and conflicts with `COUNTRIES_ONLY` restricting the field to a fixed list
  anyway (those codes aren't in it).

## Standardized API envelope: custom exception handler + paginator

**Chosen:** every DRF response funnels through
`core.exceptions.custom_exception_handler` (errors → `{status, code, message[,
errors]}`) and `core.pagination.DefaultPaginator` (lists → `{items,
current_page, items_per_page, total_pages, total_items, prev_page_url,
next_page_url, sort_by, sort_direction, search_query}`, itself nested under a
`success_response()`'s `data` key so single-object and list responses share
the same outer `{status, message, data}` shape).

**Alternatives considered:**
- *DRF's default error/pagination shapes* (`{"detail": "..."}`,
  `{"count", "next", "previous", "results"}`) — perfectly serviceable, and
  what this project used until this was explicitly requested. The downside
  that motivated the change: every client has to special-case DRF's default
  `{"detail": ...}` for errors vs. a serializer's raw field-keyed validation
  errors vs. a paginated list's `results` key vs. a plain object — three
  different shapes depending on what went wrong. One envelope means one
  parsing path for every response.
- One real bug was caught and fixed while wiring this in: the original error
  handler only attached field-level validation errors under an `"errors"` key
  when there was *more than one* of them, which meant a single-field error
  (e.g. "program must belong to selected country") silently lost its detail
  and the client only ever saw a generic "Invalid request." Fixed to always
  surface field errors when present, regardless of count — this is exactly
  the kind of AI-assisted code that needed to be read and corrected rather
  than copied as-is (see "AI assistance" below).

## JWT access token lifetime: 50 minutes

**Chosen:** `SIMPLE_JWT["ACCESS_TOKEN_LIFETIME"] = timedelta(minutes=50)`,
leaving the refresh token at SimpleJWT's 1-day default.

**Why:** SimpleJWT's out-of-the-box 5-minute access lifetime is reasonable
for production but made manual verification (Insomnia, curl, demoing the
API) tedious — the token kept expiring mid-session. 50 minutes is long
enough for a review/demo session without the refresh flow being exercised
every few minutes, short enough that a leaked token isn't valid for long.
This is a development-convenience trade-off worth revisiting for a real
deployment (shorter-lived access tokens, rotated refresh tokens).

## Rate limiting

**Chosen:** DRF's built-in `AnonRateThrottle` (30/min) and `UserRateThrottle`
(120/min), applied globally via `DEFAULT_THROTTLE_CLASSES`.

**Alternatives considered:** a dedicated per-endpoint throttle for
`records` POST (writes are more expensive / more abuse-prone than reads) was
considered but not implemented — flagged under "what I'd improve."
`django-ratelimit` or an API-gateway-level limiter were also considered and
rejected as unnecessary infrastructure for this scale.

## Pagination page size: 20, capped at 100

The assessment brief doesn't mandate a specific page size — only "pagination
where appropriate." 20 was chosen as a reasonable default for a dashboard-style
UI; `max_page_size=100` on `DefaultPaginator` caps `?page_size=` so a client
can't request an unbounded page as a cheap way to defeat pagination/rate
limiting.

---

## Reflection questions

**1. How would you deploy and maintain this application across Westeros,
Essos, and Ulthos?**
One deployment, one database (Postgres in production, per `docker-compose.yml`
locally), fronted by whatever hosting the team already runs (a single
container behind a load balancer is enough at this scale — nothing here
needs per-country infrastructure). Migrations run once against the shared
database via the standard Django flow. The only per-country "deployment"
concept is data, not infrastructure: seeding/configuring a new country is
`Country.objects.create(...)` plus whatever `CountryConfiguration` rows it
needs — no new servers, no new schemas, no redeploy. The trade-off (see
above) is that all three countries are coupled to the same release cadence
and the same outage if the shared database goes down; that's an acceptable
trade for three known countries today and the first thing to revisit if a
country needs independent uptime/regulatory isolation.

**2. How would you accommodate a country introducing a substantially
different operational workflow?**
Honestly: partially, as designed. `CountryConfiguration` gives a place to
store that a country's workflow differs (custom status transitions, extra
required fields, different record types) without a schema migration, and
`Program` already lets each country define its own programs. What's
*missing* — and would be the actual next step — is a shared service layer
that reads `CountryConfiguration` and changes behavior accordingly (e.g. a
pluggable "status transition validator" keyed by country, or a
dynamic-field layer for `OperationalRecord`). Today that interpretation layer
doesn't exist; `CountryConfiguration` is schema-ready but not yet
behavior-wired. If the divergence were extreme enough (a genuinely different
data model, not just different values), the honest answer is a new
country-specific model with its own FK to `Country`, reusing `CountryMembership`
and the permission helpers as-is — the role/access layer doesn't assume
anything about `OperationalRecord` specifically.

**3. What are the biggest architectural or technical risks in this
implementation?**
- **Isolation is enforced in application code, not the database.** Every
  queryset that touches country-scoped data must remember to filter by the
  caller's countries; nothing at the Postgres level (e.g. row-level security)
  backstops a developer who forgets. This is the single biggest risk —
  caught here by consistent `get_queryset()` scoping and tests, but it's a
  convention, not a guarantee, and it's the first thing I'd harden before
  calling this production-ready.
- **`CountryConfiguration` is unused by any actual behavior** (see
  reflection #2) — it's a schema promise, not a working feature yet.
- **No object-level audit trail.** `OperationalRecord` has `created_by` and
  timestamps but no history of status changes / edits — for beneficiary data
  that likely needs an audit log for compliance, that's a real gap.
- **Plain-APIView-based endpoints bypass DRF's generic-view conveniences**
  (automatic filterset integration, OpenAPI schema introspection) — `drf-spectacular`
  logs schema-generation warnings for them (cosmetic, not a functional bug,
  but it does mean Swagger's documentation of these endpoints is thinner than
  a `GenericAPIView`-based one would be).

**4. If you had another week, what would you improve and why?**
1. **Database-level isolation backstop** — Postgres row-level security (or at
   minimum a lint/test that asserts every `OperationalRecord`/`Program`/etc.
   queryset in every view is country-scoped) so isolation doesn't rely solely
   on developer discipline.
2. **Wire up `CountryConfiguration`** to actually drive behavior — a real
   per-country workflow example (e.g. status-transition rules read from it)
   so the "customization without code duplication" story is demonstrated
   end-to-end, not just schema-deep.
3. **Audit trail** on `OperationalRecord` status changes (a lightweight
   history table or `django-simple-history`), since compliance-relevant
   beneficiary data without one is a real gap.
4. **Tighter write-path throttling** — a stricter throttle scope specifically
   for `POST /api/v1/records/`, since writes are more expensive/abusable than
   reads and currently share the same 120/min user rate as everything else.
5. **Replace the plain-`APIView` endpoints' hand-rolled filtering** (`?country=`,
   `?status=` parsed manually) with proper `django_filter` `FilterSet`
   classes, which were already installed/configured as a `DEFAULT_FILTER_BACKEND`
   but aren't actually driving any endpoint yet — closing that gap would also
   fix the drf-spectacular schema-introspection warnings.

## AI assistance disclosure

Per the assessment's AI-use guidelines: this implementation was built
interactively with Claude Code across many incremental steps (visible in the
commit history), following a step-by-step implementation guide I supplied and
adapting it where it conflicted with the actual starter code (e.g. not
overwriting the starter's existing browser routes/templates, fixing the
`COUNTRIES_ONLY` mismatch with placeholder ISO codes, fixing the
exception-handler bug described above, and restructuring list endpoints to
nest paginated data under the standard envelope's `data` key per feedback
mid-build). Every model/view/permission decision above was reviewed and
deliberately chosen or corrected, not accepted as generated; the architecture,
trade-offs, and risks documented in this file reflect my own judgment about
this specific system, not a generic template.
