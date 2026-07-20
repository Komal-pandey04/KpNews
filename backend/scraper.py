"""
scraper.py
----------
All the logic for talking to RSS feeds and turning them into a
normalized list of article dicts, regardless of which source they
came from.

Public functions:
    fetch_news(source_id)      -> raw feedparser result (cached)
    parse_feed(parsed, ...)    -> list[Article]
    get_all_news(...)          -> convenience: fetch + parse every source
"""

from __future__ import annotations

import logging
import time
from typing import Any, Optional, TypedDict

import feedparser
import requests
from bs4 import BeautifulSoup
from dateutil import parser as date_parser

from rss_sources import SOURCES

logger = logging.getLogger("kpnews.scraper")

REQUEST_TIMEOUT_SECONDS = 8
USER_AGENT = (
    "Mozilla/5.0 (compatible; KPNewsBot/1.0; "
    "+https://github.com/your-org/kpnews)"
)

# ---------------------------------------------------------------------------
# In-memory cache: {source_id: (fetched_at_epoch, feedparser_result)}
# Cache is only invalidated by refresh_news() / cache TTL expiry, per the
# "refresh cache only when the user clicks Refresh News" requirement.
# ---------------------------------------------------------------------------
_CACHE: dict[str, tuple[float, Any]] = {}
CACHE_TTL_SECONDS = 5 * 60  # safety-net TTL even without manual refresh


class Article(TypedDict):
    headline: str
    description: str
    link: str
    image_url: Optional[str]
    source: str
    published_date: str          # ISO 8601 string
    published_display: str       # human-readable, e.g. "2 hours ago"
    category: str


class FeedFetchError(Exception):
    """Raised when a feed can't be retrieved or is invalid/empty."""


def _get_cached(source_id: str) -> Optional[Any]:
    entry = _CACHE.get(source_id)
    if not entry:
        return None
    fetched_at, data = entry
    if time.time() - fetched_at > CACHE_TTL_SECONDS:
        return None
    return data


def fetch_news(source_id: str, force_refresh: bool = False) -> Any:
    """
    Fetch and parse the raw RSS feed for a single source, using the
    in-memory cache unless force_refresh is True.

    Raises FeedFetchError on network issues, timeouts, or invalid feeds.
    Never raises an unhandled exception -- callers can rely on catching
    just FeedFetchError.
    """
    if source_id not in SOURCES:
        raise FeedFetchError(f"Unknown source id: '{source_id}'")

    if not force_refresh:
        cached = _get_cached(source_id)
        if cached is not None:
            return cached

    url = SOURCES[source_id]["url"]

    try:
        response = requests.get(
            url,
            timeout=REQUEST_TIMEOUT_SECONDS,
            headers={"User-Agent": USER_AGENT},
        )
        response.raise_for_status()
    except requests.exceptions.Timeout as exc:
        logger.error("Timeout fetching %s (%s): %s", source_id, url, exc)
        raise FeedFetchError(f"Timed out while fetching '{source_id}'.") from exc
    except requests.exceptions.ConnectionError as exc:
        logger.error("Connection error fetching %s (%s): %s", source_id, url, exc)
        raise FeedFetchError(
            f"No internet connection or unreachable source '{source_id}'."
        ) from exc
    except requests.exceptions.RequestException as exc:
        logger.error("Request error fetching %s (%s): %s", source_id, url, exc)
        raise FeedFetchError(f"Invalid RSS URL for source '{source_id}'.") from exc

    parsed = feedparser.parse(response.content)

    if parsed.bozo and not parsed.entries:
        logger.error("Malformed feed for %s (%s): %s", source_id, url, parsed.bozo_exception)
        raise FeedFetchError(f"RSS feed for '{source_id}' is malformed.")

    if not parsed.entries:
        logger.warning("Empty feed for %s (%s)", source_id, url)
        raise FeedFetchError(f"RSS feed for '{source_id}' returned no articles.")

    _CACHE[source_id] = (time.time(), parsed)
    logger.info("Fetched %d entries from %s", len(parsed.entries), source_id)
    return parsed


def format_date(raw_date: Optional[str]) -> tuple[str, str]:
    """
    Convert a raw RSS publication date string into:
        (iso_string, human_readable_relative_string)

    Falls back gracefully to 'Unknown date' if parsing fails, instead
    of raising, so one bad article never breaks the whole feed.
    """
    if not raw_date:
        return "", "Unknown date"

    try:
        dt = date_parser.parse(raw_date)
    except (ValueError, OverflowError, TypeError) as exc:
        logger.warning("Could not parse publication date '%s': %s", raw_date, exc)
        return "", "Unknown date"

    iso = dt.isoformat()

    # dateutil may return a naive datetime; normalize to UTC-aware for
    # the relative-time calculation below.
    now = dt.__class__.now(dt.tzinfo) if dt.tzinfo else dt.__class__.utcnow()
    delta = now - dt
    seconds = delta.total_seconds()

    if seconds < 0:
        display = dt.strftime("%b %d, %Y")
    elif seconds < 60:
        display = "Just now"
    elif seconds < 3600:
        display = f"{int(seconds // 60)} min ago"
    elif seconds < 86400:
        display = f"{int(seconds // 3600)} hr ago"
    elif seconds < 7 * 86400:
        display = f"{int(seconds // 86400)} d ago"
    else:
        display = dt.strftime("%b %d, %Y")

    return iso, display


def _extract_image(entry: Any) -> Optional[str]:
    """
    Try several common RSS conventions for a thumbnail image, in order
    of reliability. Returns None if nothing usable is found (the
    frontend shows a placeholder in that case).
    """
    try:
        media_content = getattr(entry, "media_content", None)
        if media_content:
            url = media_content[0].get("url")
            if url:
                return url

        media_thumbnail = getattr(entry, "media_thumbnail", None)
        if media_thumbnail:
            url = media_thumbnail[0].get("url")
            if url:
                return url

        for link in getattr(entry, "links", []):
            if link.get("type", "").startswith("image/"):
                return link.get("href")

        # Last resort: look for an <img> tag inside the description/summary HTML.
        summary_html = getattr(entry, "summary", "") or ""
        if summary_html:
            soup = BeautifulSoup(summary_html, "html.parser")
            img_tag = soup.find("img")
            if img_tag and img_tag.get("src"):
                return img_tag["src"]

    except (AttributeError, IndexError, KeyError, TypeError) as exc:
        logger.debug("Image extraction failed for an entry: %s", exc)

    return None


def _clean_headline(entry: Any) -> str:
    """
    Google News RSS (both topic feeds and search feeds) appends
    ' - Source Name' to every title. Strip that suffix using the
    entry's own <source> tag when present, so headlines display
    cleanly regardless of which source they came through.
    """
    title = getattr(entry, "title", "Untitled").strip()
    source_tag = getattr(entry, "source", None)
    source_title = None
    if isinstance(source_tag, dict):
        source_title = source_tag.get("title")
    else:
        source_title = getattr(source_tag, "title", None)

    if source_title:
        suffix = f" - {source_title}"
        if title.endswith(suffix):
            title = title[: -len(suffix)].strip()

    return title


def _clean_description(entry: Any) -> str:
    """Strip HTML tags out of the RSS summary so the frontend gets plain text."""
    raw = getattr(entry, "summary", "") or getattr(entry, "description", "") or ""
    try:
        text = BeautifulSoup(raw, "html.parser").get_text(separator=" ").strip()
    except Exception:  # noqa: BLE001 - never let a bad description break parsing
        text = raw
    return text


def parse_feed(parsed: Any, source_id: str) -> list[Article]:
    """
    Convert a feedparser result into a list of normalized Article dicts.
    A single malformed entry is skipped (and logged) rather than
    aborting the whole feed.
    """
    cfg = SOURCES[source_id]
    articles: list[Article] = []

    for entry in parsed.entries:
        try:
            raw_date = (
                getattr(entry, "published", None)
                or getattr(entry, "updated", None)
                or ""
            )
            iso_date, display_date = format_date(raw_date)

            articles.append(
                Article(
                    headline=_clean_headline(entry),
                    description=_clean_description(entry),
                    link=getattr(entry, "link", ""),
                    image_url=_extract_image(entry),
                    source=cfg["name"],
                    published_date=iso_date,
                    published_display=display_date,
                    category=cfg["category"],
                )
            )
        except (AttributeError, TypeError) as exc:
            logger.warning("Skipping malformed entry in %s: %s", source_id, exc)
            continue

    return articles


def get_all_news(
    source_ids: Optional[list[str]] = None, force_refresh: bool = False
) -> list[Article]:
    """
    Fetch + parse every requested source (defaults to all configured
    sources) and merge the results. Individual source failures are
    logged and skipped so one dead feed doesn't take down the rest.
    """
    ids = source_ids or list(SOURCES.keys())
    all_articles: list[Article] = []

    for source_id in ids:
        try:
            parsed = fetch_news(source_id, force_refresh=force_refresh)
            all_articles.extend(parse_feed(parsed, source_id))
        except FeedFetchError as exc:
            logger.error("Skipping source '%s': %s", source_id, exc)
            continue

    return all_articles


def refresh_news(source_ids: Optional[list[str]] = None) -> list[Article]:
    """Force-bypass the cache and refetch. Wired to the 'Refresh News' button."""
    return get_all_news(source_ids=source_ids, force_refresh=True)
