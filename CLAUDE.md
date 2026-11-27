# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

hushlst is a present wish list web app built with FastAPI, SQLModel and Jinja2 templates. The repo is at an early scaffold stage. `app/` has empty packages for `schema`, `models`, `dependencies`, `routers` and `services`, plus asset folders `static/` and `templates/`, and `tests/` is empty.

## Tooling and commands

Dependencies are managed with **uv** and Python **3.14** (`.python-version`, `requires-python >=3.14`).

- Install deps: `uv sync`
- Add a dependency: `uv add <pkg>` (dev-only: `uv add --dev <pkg>`)
- Run the dev server: `uv run fastapi dev` (the entrypoint is set in `pyproject.toml` under `[tool.fastapi]` as `app.main:app`, so `app/main.py` must define `app = FastAPI(...)`)
- Run tests: `uv run pytest`
- Run a single test: `uv run pytest tests/test_file.py::test_name`

No linter, formatter or type checker is configured yet.

## Conventions implied by the config

- Settings are a pydantic-settings `Settings` class in `app/dependencies/config.py`, read from `.env` (see `.env.example`). Import the `settings` instance, plus `BASE_DIR` (the `app/` folder) and `PROJECT_ROOT`, from there. `.env` is gitignored, but `.env.example` is committed.
- `ENVIRONMENT` switches the database. `development` (the default) uses a local SQLite file, `hushlst.db`. `production` requires `DATABASE_URL`, a Supabase Postgres URL that is rewritten to use the psycopg 3 driver. Engine options for each are set in `app/dependencies/database.py`.
- Routes get a database session by declaring a parameter of type `SessionDep` from `app/dependencies/database.py`. Tables are created on startup with `SQLModel.metadata.create_all`, which only covers models that have been imported by then.
- `app/static/css/output.css` is gitignored, which means CSS is meant to be a build output (likely a Tailwind CLI build). Static assets go under `app/static/`.
