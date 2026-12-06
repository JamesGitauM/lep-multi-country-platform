# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repository is

This is the **starter scaffold for a take-home Full-Stack Engineer assessment** (see `README.md`). It is a minimal Django + Bootstrap app with authentication and a placeholder dashboard wired up, but the actual assessment — the multi-tenant data model, role/permission system, REST API, and tests — is intentionally unimplemented. `core/models.py`, `core/admin.py`, and parts of `core/views.py` contain `# Assessment task:` comments marking exactly what needs to be designed and built; do not treat the current near-empty state of those files as a bug.

The required deliverables beyond code are documentation files that do not yet exist and should be created as the work progresses:
- `ARCHITECTURE.md` — multi-tenancy model, country customization, central aggregation.
- `TECHNICAL_DECISIONS.md` — choices made, alternatives considered, trade-offs.
- `API.md` — endpoints, auth, permissions, example requests/responses, errors, rate limits.
- A database ER diagram / schema doc.
- README updates for any new setup/env vars/deployment steps.

Git history matters for this assessment: commit incrementally with descriptive messages rather than squashing work into one commit.

## Commands

```bash
# Setup
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver        # http://127.0.0.1:8000/

# Local PostgreSQL + Redis (optional; SQLite is the zero-config default)
docker-compose up -d

# Tests (Django's runner; this is what currently works out of the box)
python manage.py test
python manage.py test core.tests.HealthEndpointTests   # single test case
python manage.py test core.tests.HealthEndpointTests.test_health_endpoint_returns_ok  # single test

# Coverage
coverage run manage.py test && coverage report
```

`pytest`, `pytest-django`, and `pytest-cov` are in `requirements.txt` but there is no `pytest.ini`/`pyproject.toml` `[tool.pytest.ini_options]` section yet, so `pytest` will not find `DJANGO_SETTINGS_MODULE` until that config is added — `python manage.py test` is the reliable path today.

## Architecture

**Project layout**: single Django project `ve_platform/` (settings/urls/wsgi/asgi) with one app, `core/`, containing everything — models, views, URLs, templates, admin. There is no separate API app yet; `djangorestframework` and `djangorestframework_simplejwt` are installed as dependencies but not added to `INSTALLED_APPS` or wired into any URLs — that integration is part of the assessment, not already done.

**Settings (`ve_platform/settings.py`)**: configuration is environment-driven via `django-environ`, reading `.env` (see `.env.example`). Key behavior to preserve:
- `DJANGO_SECRET_KEY` has no default in production (`DEBUG=False`) — it raises `ImproperlyConfigured` rather than silently using an insecure key. Only `DEBUG=True` falls back to a dev key.
- `DATABASE_URL` selects the database via `env.db()`; with it unset, it falls back to the committed SQLite file. Postgres is available locally through `docker-compose.yml` (mapped to `127.0.0.1:5432`), but nothing currently points `DATABASE_URL` at it by default — that's a deliberate "SQLite for a zero-dependency quick start" choice from the starter, documented in-line in settings.py.
- Production security settings (`SECURE_*`, HSTS, etc.) are explicitly left unconfigured — a gap the assessment expects to be addressed and documented, not an oversight to silently "fix" without noting it.

**Auth/URLs**: Django's built-in session auth is wired through `core/urls.py` (`/accounts/login/`, `/accounts/logout/`) using a custom `registration/login.html` template; `LOGIN_URL`/`LOGIN_REDIRECT_URL`/`LOGOUT_REDIRECT_URL` point at the `core` app's own `login`/`dashboard` names (not Django's default `accounts/profile/`). `core.views.dashboard` is `@login_required` and currently renders hardcoded country/beneficiary figures from `README.md` §5 — these are meant to be replaced by real queries once the tenant/record models exist. `core.views.health` is the one fully-built, unauthenticated endpoint (`/health/`) and the one thing `core/tests.py` currently tests — new endpoints should follow its `JsonResponse` convention unless DRF is introduced for them.

**Business domain** (from README §5–6, for context when designing models/API): LEP operates across three countries (Westeros, Essos, Ulthos) with country-scoped "operational records" (beneficiaries) and a planned three-tier role model (LEP Administrator: all-country read access; Country Administrator: manages users/records for one assigned country; Country Officer: record-level access within their assigned country). The central dashboard aggregates across countries for LEP Admins; each country also needs its own scoped dashboard. These are suggested shapes from the brief, not a fixed spec — the brief explicitly allows deviating from them as long as the reasoning is documented in `TECHNICAL_DECISIONS.md`.
