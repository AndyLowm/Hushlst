# hushlst

Share present wish lists with your family, and keep what's been bought a secret.

Make lists of things you'd like. Your family can see them and mark presents as bought, so nobody buys the same thing twice. You never see what's been bought for you.

## What it does

- **Lists:** make lists, and add, edit and delete presents with notes, a link and a price.
- **Families:** create a family, choose a member and browse their lists. Only the owner can delete it.
- **Invitations:** a family's owner generates a link. Anyone with it can log in or sign up, then accept or decline, until it expires after 7 days.
- **Buying:** mark a present on someone else's list as bought. The rest of the family sees who bought it, and only the buyer can undo it.
- **Secrecy:** your own screens never load purchases, and you can't open your own lists through a family.
- **Accounts:** sign-up is invite-only: it opens after following a family invitation link. Sign up with a username and email, log in with either. The first account, the admin, is made with a script. No email is sent: password resets use one-time links passed on by a person.

Not built yet: cancelling an invitation link.

## Built with

| | |
|---|---|
| Server | [FastAPI](https://fastapi.tiangolo.com/), Python 3.14 |
| Database | [SQLModel](https://sqlmodel.tiangolo.com/) and [Alembic](https://alembic.sqlalchemy.org/). SQLite in development, Postgres (Supabase) in production |
| Pages | [Jinja2](https://jinja.palletsprojects.com/) templates and [htmx](https://htmx.org/), self-hosted |
| Styles | [Tailwind CSS](https://tailwindcss.com/) v4, without Node |
| Passwords | Argon2, through [pwdlib](https://github.com/frankie567/pwdlib) |

## Getting started

You need [uv](https://docs.astral.sh/uv/). It installs the right Python version if you don't have it.

```sh
uv sync                                  # install dependencies
cp .env.example .env                     # the defaults work for development
uv run alembic upgrade head              # create hushlst.db
uv run python -m app.scripts.build_css   # build the CSS
uv run fastapi dev                       # http://localhost:8000
```

The first CSS build downloads the Tailwind binary. If that fails with `CERTIFICATE_VERIFY_FAILED` (common with Python from python.org on a Mac), run this once instead:

```sh
SSL_CERT_FILE=$(uv run python -m certifi) uv run python -m app.scripts.build_css
```

While changing templates or styles, rebuild automatically in a second terminal:

```sh
uv run python -m app.scripts.build_css --watch
```

To open it on your phone, connect both to the same Wi-Fi and run:

```sh
uv run fastapi dev --host 0.0.0.0
```

Then visit `http://<your computer's IP address>:8000`. Modals use [invoker commands](https://developer.mozilla.org/en-US/docs/Web/API/Invoker_Commands_API), so they need a recent browser.

## Configuration

Settings come from environment variables or `.env`.

| Variable | Default | Purpose |
|---|---|---|
| `ENVIRONMENT` | `development` | `development` uses SQLite, `production` uses Postgres and HTTPS-only cookies |
| `DATABASE_URL` | none | Postgres connection string. Required in production, ignored in development |
| `APP_URL` | `http://localhost:8000` | Public address, used in password reset and invitation links |
| `DEBUG` | `false` | Debug error pages and SQL logging. Keep off in production |

## Common tasks

| Task | Command |
|---|---|
| Run the tests | `uv run pytest` |
| Run one test | `uv run pytest tests/test_lists.py::test_name` |
| Create a migration after changing models | `uv run alembic revision --autogenerate -m "describe change"` |
| Apply migrations | `uv run alembic upgrade head` |
| Undo the last migration | `uv run alembic downgrade -1` |
| Check models and database match | `uv run alembic check` |
| Print a password reset link | `uv run python -m app.scripts.reset_password <username or email>` |
| Create the admin account | `uv run python -m app.scripts.create_admin` |
| Make an existing account the admin | `uv run python -m app.scripts.create_admin --promote <username or email>` |

Always read a generated migration. Autogenerate skips expression indexes, such as the one on `lower(name)`, when run on SQLite.

### Testing on Postgres

Most tests use in-memory SQLite, which ignores row locks. The concurrency tests in `tests/test_locking.py` are skipped unless you give them a Postgres database:

```sh
TEST_DATABASE_URL=postgresql+psycopg://localhost/<db> uv run pytest
```

They work in a temporary schema and drop it afterwards.

## How it's organised

```text
app/
├── main.py                 the app, its routers and /health
├── exception_handlers.py   turns service errors into responses
├── routers/                routes: read the request, call services, commit, respond
├── services/               the rules: permissions, locking, database queries
├── schema/                 input validation and clean-up
├── models/                 database tables
├── dependencies/           settings, database session, logged-in user, templates
├── templates/              pages, and fragments (names starting with _)
├── scripts/                CSS build and password reset
└── static/                 CSS, htmx and images
migrations/                 Alembic migrations
tests/
```

### How a click works

The home page has two sections, lists and families. Clicks inside them use htmx to swap part of the page, so the URL stays at `/`.

1. htmx sends a request, such as `GET /families/1`.
2. The route calls services, which check permission and fetch the data.
3. `render()` in `app/routers/helpers.py` returns just the fragment to htmx, or the whole page to anyone opening the URL directly.
4. htmx swaps the fragment in.

Each route fetches only what its fragment shows, and `tests/test_queries.py` counts the queries to keep it that way.

### Rules worth knowing

- **One commit per request,** in the route. Services flush but never commit.
- **Services raise their own exceptions** and know nothing about HTTP.
- **Not yours looks the same as not there:** both give a 404.
- **Owners never learn what's been bought.** Purchases are read only in `app/services/purchases.py`, for family members other than the owner.
- **Races are handled** with row locks or unique constraints.

`CLAUDE.md` has the detailed conventions.

## Deploying

There's no deployment setup in this repo yet. In general:

1. Set `ENVIRONMENT=production`, `DATABASE_URL` and `APP_URL`.
2. Install dependencies and build the CSS. `pytailwindcss` is a dev dependency, so use a plain `uv sync` for the build.
3. Run `uv run alembic upgrade head`.
4. Start it with `uv run fastapi run`, behind HTTPS.

Before opening it to the public:

- Limit login attempts. They are unlimited today.
- Turn off Supabase's Data API or enable row-level security, so tables can only be reached through the app.
- Host the app in the same region as the database, as each query is a network trip.
- Add error monitoring, and turn off `/docs`.
