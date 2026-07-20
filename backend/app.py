"""
app.py
------
FastAPI entrypoint for the KPNews backend.

Run locally:
    uvicorn app:app --reload --port 8000

Deploy on Render:
    Start command -> uvicorn app:app --host 0.0.0.0 --port $PORT

This file only wires HTTP routes to the pure functions in scraper.py
and utils.py -- it holds no scraping or business logic itself.
"""

from __future__ import annotations

import logging
import os

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
import io

from rss_sources import CATEGORIES, SOURCES, source_display_names
from scraper import FeedFetchError, get_all_news, refresh_news
from utils import export_csv, filter_by_category, filter_by_source, get_featured_article, search_news, sort_news

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("kpnews.app")

# ---------------------------------------------------------------------------
# App + CORS
# ---------------------------------------------------------------------------
app = FastAPI(
    title="KPNews API",
    description="Backend API serving live RSS headlines to the KPNews frontend.",
    version="1.0.0",
)

# Comma-separated list of allowed origins, e.g.:
#   CORS_ORIGINS=https://kpnews.vercel.app,http://localhost:5173
_default_origins = "http://localhost:3000,http://localhost:5173,http://127.0.0.1:5500"
allowed_origins = os.environ.get("CORS_ORIGINS", _default_origins).split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in allowed_origins if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Shared query pipeline
# ---------------------------------------------------------------------------
def _get_filtered_articles(
    category: str | None,
    source: str | None,
    q: str | None,
    sort: str,
    limit: int,
    force_refresh: bool = False,
):
    try:
        articles = get_all_news(force_refresh=force_refresh)
    except Exception as exc:  # noqa: BLE001 - convert any surprise error into a clean 502
        logger.exception("Unexpected error fetching news")
        raise HTTPException(status_code=502, detail="Unable to fetch news right now. Please try again shortly.") from exc

    articles = filter_by_category(articles, category)
    articles = filter_by_source(articles, source)
    articles = search_news(articles, q)
    articles = sort_news(articles, sort)

    total = len(articles)
    return articles[:limit], total


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@app.get("/api/health")
def health():
    """Simple uptime check for Render / monitoring."""
    return {"status": "ok"}


@app.get("/api/sources")
def get_sources():
    """List of available sources + categories, for populating dropdowns/chips."""
    return {
        "sources": source_display_names(),
        "categories": CATEGORIES,
    }


@app.get("/api/news")
def get_news(
    category: str | None = Query(None, description="Filter by category, e.g. 'Technology'"),
    source: str | None = Query(None, description="Filter by display source name, e.g. 'BBC News'"),
    q: str | None = Query(None, description="Search headlines, descriptions, and sources"),
    sort: str = Query("latest", pattern="^(latest|oldest)$"),
    limit: int = Query(10, ge=1, le=100),
):
    """Main headlines endpoint used by the Latest Headlines grid."""
    articles, total = _get_filtered_articles(category, source, q, sort, limit)
    return {
        "count": len(articles),
        "total_available": total,
        "articles": articles,
    }


@app.get("/api/featured")
def get_featured(category: str | None = Query(None)):
    """Returns a single article for the hero/Breaking News card."""
    try:
        articles = get_all_news()
    except Exception as exc:  # noqa: BLE001
        logger.exception("Unexpected error fetching featured article")
        raise HTTPException(status_code=502, detail="Unable to fetch featured article right now.") from exc

    articles = filter_by_category(articles, category)
    featured = get_featured_article(articles)

    if featured is None:
        raise HTTPException(status_code=404, detail="No articles available.")
    return featured


@app.post("/api/refresh")
def refresh(category: str | None = Query(None)):
    """
    Bypasses the cache and refetches every RSS source fresh.
    Wired to the frontend's 'Refresh News' button/icon.
    """
    try:
        articles = refresh_news()
    except Exception as exc:  # noqa: BLE001
        logger.exception("Unexpected error refreshing news")
        raise HTTPException(status_code=502, detail="Refresh failed. Please try again shortly.") from exc

    articles = filter_by_category(articles, category)
    return {"count": len(articles), "articles": sort_news(articles, "latest")}


@app.get("/api/export")
def export(
    category: str | None = Query(None),
    source: str | None = Query(None),
    q: str | None = Query(None),
    sort: str = Query("latest", pattern="^(latest|oldest)$"),
    limit: int = Query(100, ge=1, le=500),
):
    """Streams a CSV download of the currently filtered headlines."""
    articles, _ = _get_filtered_articles(category, source, q, sort, limit)
    csv_text = export_csv(articles)

    return StreamingResponse(
        io.StringIO(csv_text),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=kpnews_headlines.csv"},
    )


@app.exception_handler(404)
async def not_found_handler(request, exc):
    return JSONResponse(
        status_code=404,
        content={"error": "Not found", "detail": str(exc.detail)},
    )
