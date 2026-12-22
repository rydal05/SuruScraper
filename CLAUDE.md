# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

SuruScraper is a self-hosted, single-user wishlist/stock monitor for Suruga-ya (suruga-ya.com and suruga-ya.jp). It periodically scrapes product pages in a SQLite wishlist, records price / last-seen-in-stock, and (planned) sends browser push notifications. A Flask JSON API (`server/`) sits behind a React + Tailwind single-page app (`frontend/`). Several pieces are still stubs (see "Known inconsistencies").

## Commands

Run backend commands from the repo root: `config.ini` is read with a CWD-relative path (`server/scheduler.py`, `server/scrape.py`), and the DB path is resolved as `<repo>/data/database.db`.

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
flask --app server init-db               # DROPS & recreates tables from server/schema.sql, then seeds from data/seed.txt
flask --app server run --debug           # API (+ built UI) on :5000, no scheduler
flask --app server debug-fetch URL       # fetch one URL exactly like the scraper, print status/headers/Cloudflare markers, save it
python -m server.app                     # same, plus the APScheduler cron scrape job
```

Frontend (`frontend/`, Vite + React 19 + React Router + Tailwind v4):

```bash
npm run dev        # Vite dev server; proxies /api to Flask on :5000, so run Flask too
npm run build      # outputs frontend/dist, which Flask serves at /
npm test           # vitest (jsdom); single test: npx vitest run -t "lists wishlist items"
```

Python tests: the parser has pytest tests — `.venv/bin/pip install pytest`, then `.venv/bin/python -m pytest tests/test_scrape_schema.py` (fixtures in `tests/fixtures/`, including a saved suruga-ya.jp product page). Always name the file: the rest of `tests/` are scripts — `tests/test_main.py` calls `main()` at import time and rebuilds test DBs in `data/tests/test_dbs/` (untracked; create it first) from `data/tests/test_seeds/`. Run as `python -m tests.test_main`.

All pytest suites: `.venv/bin/python -m pytest tests/test_sites.py tests/test_scrape_schema.py tests/test_scrape_task.py tests/test_fetch.py tests/test_logging.py tests/test_debug_capture.py` (`pip install pytest` first). `test_scrape_task.py` runs the whole scrape → DB → `/api/items` path against the saved JP page, with no network.

## Architecture

- **`server/__init__.py` — `create_app()`**: registers `db` (teardown + `init-db` CLI) and the two blueprints, returns JSON 404 for unknown `/api/*`, and serves `frontend/dist` for everything else (any non-file path gets `index.html` so client-side routes work). `SECRET_KEY` defaults to `'dev'`; `instance/config.py` is optionally loaded.
- **API** — all JSON, errors as `{"error": ...}` with a 4xx/5xx status, successes usually carry a `message`. Auth is the Flask session cookie (same-origin in both dev and prod).
  - `server/auth.py` (`/api/auth`): `session`, `register`, `login`, `forgot-password`, `logout`. Single-account model: register only succeeds while the `user` table is empty. `login_required` returns 401 JSON.
  - `server/wishlist.py` (`/api`): `GET/POST /items` (POST takes only `url`; `server/sites.py` infers the storefront — `com` or `jp` — from the host and rejects non-Suruga-ya links; items are returned with a derived `site`; the name stays the schema default until a scrape fills it), `DELETE /items/<id>`, `POST /scrape` (synchronous; blocks for `waitTime` × item count), `GET/PUT /settings` (stored in the session only), `POST /settings/import-seed`.
- **`server/schema.sql`** — `wishlist` holds the latest scrape: `price` (NULL until first scraped), `availability` (schema.org URL), `dateLastSeen` + `timeLastSeen` (when last seen *in stock*, `%m/%d/%Y` and `%H:%M`), `lastChecked` (last successful read). Each scrape that finds a price also appends to `history_wishlist`. `init_db` splits the file on `;`, so never put a semicolon in a comment. New columns must also go in `db.ADDED_COLUMNS`: `migrate_db()` runs at app start and `ALTER TABLE`s existing databases, since `init-db` wipes data.
- **`server/db.py`** — per-request sqlite connection on `flask.g` (`get_db()`), so DB helpers need an app context. Helpers swallow `sqlite3.OperationalError` to tolerate an uninitialized DB. `wishlist.url` is UNIQUE, so inserts use `INSERT OR IGNORE` — which also silently swallows NOT NULL violations, so never insert NULL into the defaulted wishlist columns; let the schema defaults apply.
- **Scraping** — `scheduler.scrapeScheduler(app, func)` runs `func` on the `config.ini` cron (`hourSchedule`/`minuteSchedule`) inside `app.app_context()`. `scrape.suru_scrape_task()` uses a module-level `running` flag to refuse overlapping runs, returns `{total, updated, failed}` (a failed page is skipped, not fatal), sleeps `waitTime` between requests, fetches through one shared `curl_cffi` Session that impersonates Chrome (TLS/HTTP2 fingerprint plus Chrome's own default headers; target and timeout in `config.ini` `[scraper]`). `headers_generator.py` deliberately adds only `Accept-Language` per site: overriding User-Agent or other headers would contradict the Chrome fingerprint. Pages are parsed from the `<script type="application/ld+json">` Product block (`suruSchemaScrape`). EN pages give one JSON-LD object with `offers` as a dict and a numeric price; JP pages wrap it in a list, `offers` is a list, and prices are strings — the parser handles both and picks the cheapest in-stock offer. suruga-ya.jp sits behind Cloudflare; a challenge response (403/503 "Just a moment..." or `cf-mitigated: challenge`) is logged as such and the item counts as failed. An interactive challenge can't be passed by any fingerprint.
- **Frontend** — `src/lib/api.js` is the only place that calls `fetch`. `lib/session.jsx` holds `{accountExists, user}` from `/api/auth/session`; `components/RequireAuth` redirects to `/register` (no account yet) or `/login`. `lib/flash.jsx` mimics Flask's `flash()`: pass `navigate(to, { state: { flash: [msg] } })` to show a message on the next page, or call `flash(msg)` for the current page; both clear on navigation.
- **Styling** — Tailwind is imported *without Preflight* (`src/index.css`), on purpose: the design depends on browser-default headings, form controls and tables carried over from the old Jinja templates. Site colors are `@theme` tokens (`page`, `brand`, `footer-light`, `footer-dark`). Header/footer placeholder text ("hamburger here", "notif bell", footer box labels) is the author's design scaffolding — keep it unless asked.
- **Failed-response captures** — `server/debug_capture.save_response()` (called by `getSoup` for every non-200) writes the body and a JSON of request/response details plus parsed Cloudflare challenge markers (`cType`, `cRay`, …) to `data/debug_responses/` (gitignored; `config.ini` `[scraper]` `save_failed_responses`/`debug_dir`/`keep_responses`). `tests/conftest.py` disables it for every test so nothing lands in `data/`.
- **Logging** — `server/logger.configure_logging()` (called from `create_app()`, skipped for `TESTING` apps) puts a console handler and a rotating `<repo>/server.log` handler on the *root* logger, so modules just use `logging.getLogger(__name__)`; never call `logging.info(...)` on the root directly or attach handlers to a module logger. Level/file come from `config.ini` `[logging]`, overridable with `LOG_LEVEL` / `LOG_FILE` env vars. Scrapes log one `[i/N]` line per fetch and per result plus a start/finish summary; `DEBUG` adds request headers and parsed fields. Note `from server import logger` gives the Logger object in `server/__init__.py`, not the `server.logger` module.
- `server/notify.py`, `server/server.py`, `pyproject.toml` are empty placeholders; `frontend/src/lib/notifications.js` is an unwired browser-notification stub. `log.tx` is the author's TODO list.

## Known inconsistencies (check before relying on them)

- `Dockerfile` runs `gunicorn app.main:app` (gunicorn isn't in requirements, module doesn't exist) and doesn't build the frontend; `docker-compose.yml` runs `python app.py` and `./scraper/scrape.py`; `builder.zsh` uses `flask -app`. None match the current layout.
- `tests/test_autodb.py` still points at `suruscrapr/schema.sql`.
- `db.update_item` accepts but doesn't persist availability/description/image. The Settings page values (scan interval, theme, notification target) are stored but not applied anywhere.
