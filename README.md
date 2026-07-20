# KPNews

KPNews is a live news dashboard: a FastAPI backend pulls and normalizes
headlines from multiple RSS feeds, and a static HTML/CSS/JS frontend
displays them in a clean, card-based UI with filtering, search, CSV
export, and dark mode.

The two halves deploy independently:

| Part      | Stack                          | Host    |
|-----------|---------------------------------|---------|
| Frontend  | Static HTML/CSS/JS              | Vercel  |
| Backend   | Python 3.12, FastAPI, feedparser| Render  |

> **Note on stack:** the original spec called for a Streamlit app. Streamlit
> bundles frontend and backend into one Python process, which doesn't fit a
> "static site on Vercel + API on Render" deployment. This version keeps the
> UI you already have and swaps the backend for a small **FastAPI REST API**
> instead, so the frontend can call it over HTTP from anywhere.

---

## Project Structure

```
KPNews/
├── backend/                 # Deploy to Render
│   ├── app.py                # FastAPI app + routes
│   ├── scraper.py             # fetch_news, parse_feed, format_date, caching
│   ├── utils.py                # filter_by_category, search_news, sort_news, export_csv, get_featured_article
│   ├── rss_sources.py           # registry of RSS feeds + categories
│   ├── requirements.txt
│   └── render.yaml               # Render deploy blueprint (optional)
├── frontend/                 # Deploy to Vercel
│   ├── index.html              # the whole UI (HTML + CSS + JS, no build step)
│   └── vercel.json
└── README.md
```

---

## Features

- Live headlines from four RSS sources: **Google News** (topic feeds), **BBC News** (official feeds), **Reuters** (see note below), and **TechCrunch** — plus **Hacker News** included as a bonus example of how easily a new source can be added
- Category filter chips: Technology, Business, Sports, Science, Health, Entertainment
- Source dropdown, headline-count selector, and debounced search across headline/description/source
- Sort by latest or oldest
- Featured "Breaking News" hero card (most recent headline)
- Export currently-filtered headlines as CSV
- Copy visible headlines to clipboard
- Manual refresh that bypasses the server-side cache
- In-memory caching (5 min TTL) so repeated requests don't hammer RSS sources
- Dark mode, responsive layout, loading skeletons
- Structured logging and defensive error handling — a dead feed or malformed entry never crashes the app

### A note on Reuters

Reuters retired its public RSS feeds in 2020 and has never published an
official replacement. To still deliver live Reuters headlines without an
API key, `rss_sources.py` uses a Google News query scoped to
`reuters.com` (`allinurl:reuters.com`) — a standard, widely-used
workaround that returns valid RSS with real Reuters articles and links.
If Reuters ever republishes an official feed, swap the URL in
`rss_sources.py` and nothing else needs to change.

Google News also appends `" - Source Name"` to every headline it
serves; `scraper.py` strips that suffix automatically using the feed's
own `<source>` tag, so headlines display cleanly no matter which
source they came through.

---

## Backend

### Functions (per the original spec)

| Function              | Location       | Behavior |
|-----------------------|----------------|----------|
| `fetch_news()`        | `scraper.py`   | Fetches + caches one RSS source, raises `FeedFetchError` on failure |
| `parse_feed()`        | `scraper.py`   | Normalizes raw feed entries into `Article` dicts |
| `filter_by_category()`| `utils.py`     | Filters articles by category |
| `search_news()`       | `utils.py`     | Case-insensitive search across headline/description/source |
| `sort_news()`         | `utils.py`     | Sorts by latest or oldest |
| `export_csv()`        | `utils.py`     | Builds a CSV string (Headline, Source, Date, Link, Description) |
| `refresh_news()`      | `scraper.py`   | Bypasses cache, refetches everything |
| `get_featured_article()` | `utils.py`  | Returns the most recent article for the hero card |
| `format_date()`       | `scraper.py`   | Converts raw RSS dates into ISO + human-readable ("2 hr ago") |

### API Endpoints

| Method | Path            | Description |
|--------|-----------------|--------------|
| GET    | `/api/health`   | Health check |
| GET    | `/api/sources`  | Available sources + categories (populates dropdowns) |
| GET    | `/api/news`     | Main headlines feed. Query params: `category`, `source`, `q`, `sort` (`latest`\|`oldest`), `limit` |
| GET    | `/api/featured` | Single most-recent article, optionally filtered by `category` |
| POST   | `/api/refresh`  | Bypasses cache and refetches all sources |
| GET    | `/api/export`   | Streams a CSV download of the filtered headlines |

### Data structure (`Article`)

```json
{
  "headline": "string",
  "description": "string",
  "link": "string",
  "image_url": "string | null",
  "source": "string",
  "published_date": "2026-07-19T10:00:00+00:00",
  "published_display": "4 hr ago",
  "category": "Technology"
}
```

### Local development

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app:app --reload --port 8000
```

Visit `http://localhost:8000/docs` for interactive Swagger docs.

### Deploying to Render

1. Push this repo to GitHub.
2. In Render: **New → Web Service**, connect the repo, set the root
   directory to `backend/`.
3. Render will pick up `render.yaml`, or set manually:
   - **Build command:** `pip install -r requirements.txt`
   - **Start command:** `uvicorn app:app --host 0.0.0.0 --port $PORT`
4. Add an environment variable `CORS_ORIGINS` set to your Vercel URL(s),
   comma-separated, e.g.:
   `https://kpnews.vercel.app,http://localhost:3000`

---

## Frontend

Plain HTML/CSS/JS, no build step or framework — just `index.html`.

### Connecting it to your backend

Near the top of `frontend/index.html`, set:

```html
<script>window.KPNEWS_API_BASE = "https://your-backend.onrender.com";</script>
```

For local development against a locally-running backend, leave it as
`http://localhost:8000`.

### Deploying to Vercel

1. Push this repo to GitHub.
2. In Vercel: **New Project**, import the repo, set the root directory
   to `frontend/`.
3. Framework preset: **Other** (it's a static site — no build command
   needed).
4. Deploy. Update `window.KPNEWS_API_BASE` to point at your live Render
   URL before (or after) deploying.

---

## Dependencies

**Backend:** fastapi, uvicorn, requests, beautifulsoup4, feedparser, pandas, python-dateutil
**Frontend:** none (vanilla HTML/CSS/JS, Google Fonts via CDN)

---

## Future Improvements

- Persist a small SQLite cache so cold starts on Render's free tier don't re-fetch every feed
- Pagination instead of a flat `limit`
- Per-user saved bookmarks (currently client-side only, resets on reload)
- Add more RSS sources without code changes (load `rss_sources.py` config from a JSON/YAML file or env var)
- Rate limiting on `/api/refresh` to avoid hammering upstream RSS feeds
