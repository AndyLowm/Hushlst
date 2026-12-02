# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

hushlst is a present wish list web app built with FastAPI, SQLModel and Jinja2 templates. The database models (`app/models/`), input schemas with normalising types (`app/schema/`), text clean-up helpers (`app/utils.py`) and Alembic migrations (`migrations/`) are in place. In-house auth (sign-up, login, database-backed sessions, password reset links without email) is built in `app/services/auth.py`, `app/services/password_reset.py`, `app/dependencies/auth.py` and `app/routers/auth.py`. Tests are in `tests/`. `tests/conftest.py` provides `engine`, `session` and `client` fixtures on an in-memory SQLite database. `client` skips the sign-up invitation check; use `invite_only_client` to test it.

## Tooling and commands

Dependencies are managed with **uv** and Python **3.14** (`.python-version`, `requires-python >=3.14`).

- Install deps: `uv sync`
- Build the CSS: `uv run python -m app.scripts.build_css` (minified, also used on deploy), or add `--watch` to rebuild while working. No Node: it runs the Tailwind v4 standalone CLI through `pytailwindcss` (a dev dependency) and downloads the binary on first run. The Tailwind version is pinned in that script.
- Add a dependency: `uv add <pkg>` (dev-only: `uv add --dev <pkg>`)
- Run the dev server: `uv run fastapi dev` (the entrypoint is set in `pyproject.toml` under `[tool.fastapi]` as `app.main:app`, so `app/main.py` must define `app = FastAPI(...)`)
- Run tests: `uv run pytest`
- Run the row-locking tests (skipped otherwise; they need Postgres and work in a throwaway schema): `TEST_DATABASE_URL=postgresql+psycopg://localhost/<db> uv run pytest tests/test_locking.py`
- Run a single test: `uv run pytest tests/test_file.py::test_name`
- Create a migration after changing models: `uv run alembic revision --autogenerate -m "describe change"`. Always read the generated file: autogenerate skips expression indexes (such as `lower(name)`) on SQLite, so those must be added by hand.
- Print a password reset link (admin fallback): `uv run python -m app.scripts.reset_password <username or email>`
- Create the admin account (sign-up is invite-only, so the first account comes from here): `uv run python -m app.scripts.create_admin`, or `--promote <username or email>` for an existing account. `User.is_admin` marks it.
- Apply migrations: `uv run alembic upgrade head`. Undo the last one: `uv run alembic downgrade -1`. Check models and DB match: `uv run alembic check`.

No linter, formatter or type checker is configured yet.

## Conventions implied by the config

- Settings are a pydantic-settings `Settings` class in `app/dependencies/config.py`, read from `.env` (see `.env.example`). Import the `settings` instance, plus `BASE_DIR` (the `app/` folder) and `PROJECT_ROOT`, from there. `.env` is gitignored, but `.env.example` is committed.
- `ENVIRONMENT` switches the database. `development` (the default) uses a local SQLite file, `hushlst.db`. `production` requires `DATABASE_URL`, a Supabase Postgres URL that is rewritten to use the psycopg 3 driver. Engine options for each are set in `app/dependencies/database.py`.
- Routes get a database session by declaring a parameter of type `SessionDep` from `app/dependencies/database.py`. The schema is owned by Alembic migrations; the app does not create tables on startup. `migrations/env.py` reuses the app's `engine`, so `ENVIRONMENT` picks the database for migrations too.
- Every table model must be imported in `app/models/__init__.py`, which also sets the constraint naming convention. Datetime columns use `sa_type=DateTime(timezone=True)`.
- SQLite foreign keys are enforced via `enable_sqlite_foreign_keys()` in `app/dependencies/database.py`.
- Text input is normalised in the Pydantic schemas (`app/schema/types.py`), not on the `table=True` models, which skip validation.
- `app/static/css/output.css` is a gitignored Tailwind build output, so edit `app/static/css/input.css` instead. Tailwind only looks for classes in `app/templates/` (set by `source()` in `input.css`). Static assets go under `app/static/`.

## Templates and htmx

- Logged-out pages extend `base.html`. Logged-in pages extend `app_base.html`, which adds htmx and the "Hi … / Log out" header, and need `user` in their context.
- htmx 2.0.11 is self-hosted at `app/static/js/htmx.min.js` (committed, no Node). Its config in `app_base.html` swaps in 400 responses, so form errors use status 400.
- Templates starting with `_` are fragments: the full page includes them, and routes return them alone to htmx. Routes do this with `render()` (`app/routers/helpers.py`), passing the fragment, a context dictionary with only what that fragment shows, the full `page`, a `page_context` function and a status code. `render()` calls `page_context` (usually `lambda: home_context(session, user)`) only for a full page, so fragments don't run queries they don't use; `tests/test_queries.py` counts them. Modal bodies load when opened. Helpers may build context (such as `list_context()`), but only `render()` builds the response. Forms also work without JavaScript.
- Families (`app/routers/families.py`, `app/services/families.py`) show in the home page's families section. Only members can open one. What's been bought (`app/services/purchases.py`) shows only in a family member's list modal, and `get_member()` refuses the viewer, so owners never see it.
- Form fields use the macros in `app/templates/macros/forms.html`.

## Auth

- Sign-up is invite-only: `require_signup_invitation` (`app/dependencies/invitations.py`) needs a valid family invitation cookie on both `GET` and `POST /signup`.
- The admin screen (`/admin`, `app/routers/admin.py`, `app/services/admin.py`) shows app-wide counts. Its route declares `user: AdminUserDep`, which shows non-admins the not-found page.
- Protected routes declare `user: CurrentUserDep` (redirects logged-out visitors to `/login`); pages that work either way use `OptionalUserDep`. Both live in `app/dependencies/auth.py`.
- Passwords are hashed with pwdlib (Argon2). Session cookies and reset links hold random tokens; the database stores only their SHA-256 hash (`hash_token` in `app/utils.py`).
- There is no email. Reset links are made with `create_reset_token()` and delivered by a person: the family owner (passing `created_by`) or the admin CLI. A reset uses up the token, deletes the user's sessions and their other unused tokens.
- SQLite returns naive datetimes; wrap them in `as_utc()` before comparing with `datetime.now(UTC)`.
- Business rules belong in `app/services/`; routes stay thin. Services never commit or roll back: they `flush()` when they need an id or a constraint check. Custom exceptions from services are turned into responses in `app/exception_handlers.py`; routes only catch one to re-render a form. Lock with `with_for_update()` where a request reads, decides, then writes (see `lock_user`). Routes (and script `main()`s) call `session.commit()` once, before building the success response, and `session.rollback()` if a failed flush is handled and the request carries on. Templates come from `app/dependencies/templates.py`.
