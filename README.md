# SuruScraper

SuruScraper is a self-hosted wishlist and stock tracker for shoppers on [Suruga-ya](https://www.suruga-ya.com) (the English/international store) and [Suruga-ya.jp](https://www.suruga-ya.jp) (the Japanese store). You give it product links; it visits those pages on a schedule, records the current price and stock status, remembers when each item was last seen in stock, and keeps a price history in a private SQLite database. Everything is viewed and managed from a small web app.

It is built for one person running it on their own machine: a single account, a local database, and a gentle request rate.

## Contents

- [Features](#features)
- [How it works](#how-it-works)
- [Scraping methodology](#scraping-methodology)
- [Data model](#data-model)
- [Backend API](#backend-api)
- [Frontend](#frontend)
- [Configuration](#configuration)
- [Setup](#setup)
- [Development and testing](#development-and-testing)
- [Debugging blocked requests](#debugging-blocked-requests)
- [Project layout](#project-layout)
- [Known limitations](#known-limitations)
- [Tech stack](#tech-stack)

## Features

**Working now**

- Track products from both suruga-ya.com and suruga-ya.jp by pasting the product URL. The store is detected from the link, and links from any other site are rejected.
- Scheduled scraping on a configurable cron schedule, plus a **Scrape Now** button.
- Per item: current price, stock status, the date and time it was **last seen in stock**, and when it was last checked.
- Price history: every successful scrape that finds a price is appended to a history table.
- A clear report for every run, e.g. "updated 3 of 5 items, 2 could not be read". One item failing never stops the rest.
- Detailed terminal and file logging, and saved copies of failed responses for debugging.
- Private by default: one local account, password-hashed, with a session cookie.

**Planned / not wired up yet**

- Browser push notifications (`frontend/src/lib/notifications.js` is a stub).
- The Settings page's notification target, scan interval and theme are stored for the session but not applied yet. The schedule actually used comes from `config.ini`.
- Docker deployment (the `Dockerfile` and `docker-compose.yml` predate the current layout; see [Known limitations](#known-limitations)).

## How it works

```
 ┌──────────────── Browser ─────────────────┐
 │  React SPA (Vite build, React Router)    │
 │  Home · Settings · Login/Register        │
 └───────────────┬──────────────────────────┘
                 │  fetch /api/*  (JSON, session cookie)
 ┌───────────────▼──────────────────────────┐
 │  Flask app  (server/)                    │
 │   auth.py      /api/auth/*               │
 │   wishlist.py  /api/items, /api/scrape,  │
 │                /api/settings             │
 │   serves frontend/dist for all other URLs│
 │                                          │
 │   scheduler.py ── APScheduler cron ──┐   │
 │                                      ▼   │
 │   scrape.py  fetch ─▶ parse ─▶ store     │
 │      │ curl_cffi (Chrome profile)        │
 │      │ BeautifulSoup + lxml, JSON-LD     │
 │   db.py  sqlite3 ──▶ data/database.db    │
 └──────┼───────────────────────────────────┘
        ▼
  suruga-ya.com / suruga-ya.jp product pages
```

- **One process, one port.** In production Flask serves both the JSON API and the built React app from `frontend/dist`. Any path that isn't a file or an `/api/` route returns `index.html`, so client-side routes such as `/settings` work when you reload the page.
- **The scraper runs inside the web app.** `python -m server.app` starts an APScheduler `BackgroundScheduler` next to the web server. Each scheduled job runs inside a Flask app context, so it uses the same database helpers as the API. Only one scrape can run at a time; if one is already running, the next request is refused (or skipped, for a scheduled run).
- **Manual scrapes are synchronous.** `POST /api/scrape` returns when the run finishes, which takes roughly `waitTime` × the number of items. The Home page disables the button meanwhile and refreshes the table afterwards.

## Scraping methodology

### 1. Fetching

Pages are fetched with [curl_cffi](https://github.com/lexiforest/curl_cffi). It wraps curl-impersonate, so the request's TLS handshake (its JA3/JA4 fingerprint), HTTP/2 settings and default headers match a real Chrome build, which plain Python `requests` can't do. Specifically:

- A single `curl_cffi` `Session(impersonate="chrome")` is shared by all requests, so cookies and connections carry over between pages the way they would in a browser tab. The profile is set in `config.ini` (`impersonate`); `chrome` means the newest Chrome profile the installed curl_cffi ships.
- Chrome's own headers are left alone. `server/headers_generator.py` only adds an `Accept-Language` that fits the store: Japanese-first for `.jp`, English for `.com`. Overriding the User-Agent or other headers would contradict the Chrome fingerprint, which is itself a bot signal.
- Requests are spaced `waitTime` seconds apart (3 s by default) and time out after `timeout` seconds.
- Responses are sorted into OK (200), **Cloudflare challenge** (a 403/503 with `cf-mitigated: challenge` or a "Just a moment..." page), **maintenance/unavailable** (503), other HTTP errors, and connection errors. Each gets its own log message, and every non-200 response is [saved for inspection](#debugging-blocked-requests).

### 2. Parsing

Both stores embed [schema.org](https://schema.org/Product) structured data in the page as `<script type="application/ld+json">` blocks. SuruScraper reads that data instead of the visible HTML, so a change to the page's look doesn't break it, and one parser covers both stores.

`suruSchemaScrape()` in `server/scrape.py`:

1. Collects every `ld+json` block, skipping any that aren't valid JSON.
2. Walks each block (a single object, a list of objects, or an `@graph`) and takes the first node whose `@type` is `Product`. Other blocks, such as the `BreadcrumbList`, are ignored.
3. Normalises the differences between the two stores:

   | | suruga-ya.com | suruga-ya.jp |
   |---|---|---|
   | Top level | a single object | a list `[ {...} ]` |
   | `offers` | one `Offer` object | a list of `Offer` objects |
   | `price` | number | string, e.g. `"2500"` |
   | Text fields | plain | often padded with full-width spaces (U+3000) |

4. Picks the offer to report: an **in-stock** offer if there is one, otherwise the cheapest.
5. Parses the price with `Decimal` (commas are allowed). Whole amounts become integers.
6. Returns the product ID, name, price, availability (the schema.org URL, e.g. `https://schema.org/InStock`), description and image.

### 3. Storing

For each item that was read successfully:

- `price` and `availability` are overwritten with the new values. If a page has no price, the last known price is kept.
- `dateLastSeen` / `timeLastSeen` only change when the item is **in stock**, so for an out-of-stock item they still show the last time it could be bought.
- `lastChecked` records when the page was last read successfully.
- If a price was found, a row is appended to `history_wishlist`.

A page that can't be fetched or parsed is counted as failed and skipped. A crash on one item is logged with its traceback and the run carries on.

## Data model

SQLite, created from `server/schema.sql`:

| Table | Purpose |
|---|---|
| `user` | The single account (username + Werkzeug password hash). |
| `wishlist` | One row per tracked product. `url` is unique. Holds `SuruID`, `name`, `price` (NULL until first scraped), `availability`, `dateLastSeen`, `timeLastSeen`, `lastChecked`, plus `cleaned`/`visible` flags reserved for later. |
| `history_wishlist` | One row per successful scrape with a price: `wishlist_id`, `SuruID`, `price`, `availability`, `seen_datetime`. Deleted along with its item. |
| `stats_wishlist` | Reserved for aggregate statistics; not written yet. |

**Upgrading without data loss.** `flask --app server init-db` drops and recreates every table, which wipes the database. To avoid needing it for upgrades, `db.migrate_db()` runs every time the app starts and uses `ALTER TABLE` to add any column listed in `db.ADDED_COLUMNS` that an existing database is missing. When you add a column, add it to `schema.sql` *and* to `ADDED_COLUMNS`.

## Backend API

All endpoints take and return JSON. Errors come back as `{"error": "..."}` with a 4xx/5xx status; successes usually include a human-readable `message`. Authentication uses Flask's signed session cookie, and every endpoint except `/api/auth/*` requires a logged-in user.

| Method | Path | Description |
|---|---|---|
| GET | `/api/auth/session` | `{account_exists, user}`, used by the UI to choose between register and login. |
| POST | `/api/auth/register` | Create the account. Only works while no account exists (single-user). |
| POST | `/api/auth/login` · `/api/auth/logout` | Start or end the session. |
| POST | `/api/auth/forgot-password` | Generate a temporary password and return it (local-only recovery). |
| GET | `/api/items` | All tracked items, each with a derived `site` (`com` / `jp`). |
| POST | `/api/items` | `{url}`. Detects the store, adds `https://` if missing, rejects non-Suruga-ya links and duplicates. |
| DELETE | `/api/items/<id>` | Remove an item and its price history. |
| POST | `/api/scrape` | Run a scrape now; returns `{total, updated, failed}` and a summary message. |
| GET / PUT | `/api/settings` | Dashboard settings, stored in the session. |
| POST | `/api/settings/import-seed` | Add any new links from `data/seed.txt` (existing items are kept). |

## Frontend

- **Vite + React 19 + React Router 7.** `frontend/src/lib/api.js` is the only module that calls `fetch`. `lib/session.jsx` keeps track of the logged-in user and whether an account exists, and `components/RequireAuth` sends visitors to `/register` (no account yet) or `/login`.
- **Flash messages.** `lib/flash.jsx` mirrors Flask's `flash()`. To show a message on the next page, pass it with the navigation (`navigate(to, { state: { flash: [msg] } })`); for the current page, call `flash(msg)`. Both kinds clear on the next navigation.
- **Tailwind CSS v4, without its Preflight reset.** The site was ported from server-rendered Jinja templates, and its look relies on the browser's default headings, form controls and tables. Loading Tailwind's theme and utility layers without Preflight (`src/index.css`) keeps that look while still allowing Tailwind classes for layout. Site colours are `@theme` tokens: `page`, `brand`, `footer-light`, `footer-dark`.
- **Dev proxy.** `npm run dev` serves the UI with hot reload and forwards `/api` to Flask on port 5000. Because everything is same-origin, the session cookie works without any CORS setup.

## Configuration

`config.ini` is read from the repository root:

| Section | Key | Default | Meaning |
|---|---|---|---|
| `[settings]` | `waitTime` | `3.0` | Seconds to wait between page requests. |
| | `hourSchedule`, `minuteSchedule` | `*`, `0` | APScheduler cron fields: by default, hourly on the hour. |
| `[scraper]` | `impersonate` | `chrome` | curl_cffi browser profile, e.g. `chrome154` to pin one. |
| | `timeout` | `15` | Request timeout in seconds. |
| | `save_failed_responses` | `true` | Save non-200 responses to `debug_dir`. |
| | `debug_dir`, `keep_responses` | `data/debug_responses`, `50` | Where captures go and how many to keep. |
| `[logging]` | `level` | `INFO` | `DEBUG` adds request headers and parsed fields. |
| | `file`, `max_bytes`, `backups` | `server.log`, `1000000`, `3` | Rotating log file (relative paths are resolved from the repo root). |
| `[notifications]` | `scrapeNotif`, `stockNotif` | `True` | Reserved for notifications; not used yet. |

The environment variables `LOG_LEVEL` and `LOG_FILE` override the logging settings, e.g. `LOG_LEVEL=DEBUG python -m server.app`.

## Setup

Requirements: Python 3.14 (with `venv`) and Node.js 20.19+ or 22.12+ (required by Vite 8).

```bash
# Backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/flask --app server init-db        # first time only: creates data/database.db, seeds from data/seed.txt

# Frontend
cd frontend && npm install && npm run build && cd ..

# Run (UI + API on http://localhost:5000, with the scrape schedule)
.venv/bin/python -m server.app
```

Open http://localhost:5000, create the account on first visit, then paste product links into **Product URL** on the Home page.

`flask --app server run --debug` also works, but it doesn't start the scheduler; use it when you only want the API and UI.

## Development and testing

```bash
# Frontend with hot reload (keep Flask running on :5000 in another terminal)
cd frontend && npm run dev

# Frontend tests (Vitest + Testing Library, jsdom)
cd frontend && npm test

# Backend tests (pytest; nothing touches the network)
.venv/bin/pip install pytest
.venv/bin/python -m pytest tests/test_sites.py tests/test_scrape_schema.py tests/test_scrape_task.py \
    tests/test_fetch.py tests/test_logging.py tests/test_debug_capture.py
```

Always name the test files: the other files in `tests/` are older scripts, and `tests/test_main.py` runs as soon as it's imported.

The backend tests cover URL/store detection, the JSON-LD parser (using a saved suruga-ya.jp product page in `tests/fixtures/`), a full scrape from page to database to `/api/items`, the curl_cffi fetch layer, logging, and failed-response capture. Network calls are always mocked or sent to a local stand-in server, and `tests/conftest.py` stops tests from writing captures into `data/`.

## Debugging blocked requests

Every non-200 response is saved to `data/debug_responses/` (gitignored) as two files:

- `<time>_<site>_<status>.html`: the exact body that came back;
- `<time>_<site>_<status>.json`: the impersonation profile and extra headers sent, status, final URL, HTTP version, timing, server IP, redirects, response headers and cookie names, and, for Cloudflare pages, the challenge's own markers (`cType` such as `managed`, `cRay`, zone).

To check a single link exactly the way the scraper fetches it:

```bash
.venv/bin/flask --app server debug-fetch https://www.suruga-ya.jp/product/detail/186036295
```

This prints the result, the key headers, any challenge markers, and whether a product block was found, then saves the capture.

Logs go to the terminal and to `server.log`, one line per fetch and per result. Illustrative output:

```
INFO    server.scrape: Manual scrape started: 5 items, 3.0s between requests, impersonating chrome
INFO    server.scrape: [1/5] GET https://www.suruga-ya.jp/product/detail/186036295 -> HTTP 200 in 0.84s (116 KB)
INFO    server.scrape: [1/5] Updated 'HellSinker[…]': price 2500 (was N/A), in stock, last seen updated
ERROR   server.scrape: [2/5] GET https://www.suruga-ya.jp/... -> blocked by Cloudflare challenge (HTTP 403) in 0.31s
INFO    server.scrape: Manual scrape finished in 15.2s: 4 updated, 1 failed, 5 total
```

## Project layout

```
server/            Flask app
  __init__.py      app factory: blueprints, logging, migrations, serves frontend/dist
  auth.py          /api/auth/*  (single-account login)
  wishlist.py      /api/items, /api/scrape, /api/settings
  scrape.py        fetch (curl_cffi) → parse (JSON-LD) → store; debug-fetch command
  sites.py         suruga-ya.com / .jp detection from a URL
  db.py            sqlite helpers, init-db, migrate_db
  schema.sql       table definitions
  scheduler.py     APScheduler cron job
  logger.py        logging setup
  debug_capture.py saving failed responses
frontend/          Vite + React + Tailwind single-page app
tests/             pytest suites and fixtures
data/              seed.txt, database.db (local, gitignored), debug_responses/
config.ini         schedule, scraper, logging settings
```

## Known limitations

- **Cloudflare on suruga-ya.jp.** The Japanese store sits behind Cloudflare, which can answer automated requests with a *managed challenge*: a JavaScript check that sometimes includes a "Verify you are human" box. A real browser runs it; SuruScraper can't, so items that get challenged count as failed and are logged and saved for inspection. Chrome impersonation changes how requests look, but whether a challenge is served is Cloudflare's call. SuruScraper does not try to solve or get around these challenges.
- **suruga-ya.com maintenance.** The .com store sometimes returns a maintenance page (HTTP 503); affected items are reported as unavailable for that run.
- **Docker.** `Dockerfile`, `docker-compose.yml` and `builder.zsh` predate the current layout. They don't build the frontend, and they point at modules and paths that no longer exist. Use the [Setup](#setup) steps for now.
- **Single user, local use.** There is one account; password recovery displays a temporary password in the UI, and the default `SECRET_KEY` is `dev`. Set a real key in `instance/config.py` before exposing the app beyond your own machine.

## Tech stack

| Layer | Technology |
|---|---|
| Language / runtime | Python 3.14, Node.js |
| Web backend | Flask 3.1, Werkzeug (password hashing, dev server) |
| Scheduling | APScheduler 3.11 (`BackgroundScheduler`, cron trigger) |
| Fetching | curl_cffi 0.17 (Chrome TLS/HTTP2 impersonation) |
| Parsing | BeautifulSoup 4 with the lxml parser; schema.org JSON-LD |
| Storage | SQLite via Python's `sqlite3` |
| Frontend | React 19, React Router 7, Vite 8 |
| Styling | Tailwind CSS 4 (no Preflight) |
| Testing | pytest; Vitest 5 + Testing Library + jsdom |
