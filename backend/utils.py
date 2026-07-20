"""
utils.py
--------
Pure, stateless helper functions that operate on already-fetched
article lists: filtering, searching, sorting, CSV export, and picking
a featured headline.

Kept separate from scraper.py so these can be unit tested without
any network access.
"""

from __future__ import annotations

import csv
import io
import logging
from typing import Optional

from dateutil import parser as date_parser

from scraper import Article

logger = logging.getLogger("kpnews.utils")


def filter_by_category(articles: list[Article], category: Optional[str]) -> list[Article]:
    """Return only articles matching `category` (case-insensitive). No-op if None/'All'."""
    if not category or category.lower() == "all":
        return articles
    return [a for a in articles if a["category"].lower() == category.lower()]


def filter_by_source(articles: list[Article], source_name: Optional[str]) -> list[Article]:
    """Return only articles whose display source name matches (case-insensitive)."""
    if not source_name or source_name.lower() == "all":
        return articles
    return [a for a in articles if a["source"].lower() == source_name.lower()]


def search_news(articles: list[Article], query: Optional[str]) -> list[Article]:
    """
    Case-insensitive substring search across headline, description,
    and source. Empty/None query returns the input unchanged.
    """
    if not query:
        return articles
    q = query.strip().lower()
    if not q:
        return articles

    return [
        a
        for a in articles
        if q in a["headline"].lower()
        or q in a["description"].lower()
        or q in a["source"].lower()
    ]


def sort_news(articles: list[Article], order: str = "latest") -> list[Article]:
    """
    Sort by publication date. `order` is 'latest' (default) or 'oldest'.
    Articles with unparsable dates are pushed to the end rather than
    raising an error.
    """
    def sort_key(article: Article):
        try:
            return date_parser.parse(article["published_date"]) if article["published_date"] else None
        except (ValueError, OverflowError, TypeError):
            return None

    with_date = [a for a in articles if sort_key(a) is not None]
    without_date = [a for a in articles if sort_key(a) is None]

    reverse = order.lower() != "oldest"
    with_date.sort(key=sort_key, reverse=reverse)

    return with_date + without_date


def get_featured_article(articles: list[Article]) -> Optional[Article]:
    """
    Return the most recent headline to use as the hero/featured card.
    Assumes `articles` is not yet sorted; sorts a copy internally.
    """
    if not articles:
        return None
    return sort_news(articles, order="latest")[0]


def export_csv(articles: list[Article]) -> str:
    """
    Build a CSV string (Headline, Source, Date, Link, Description) for
    the currently displayed articles. Returns the CSV as text so the
    API layer can stream it as a file download.

    Uses the standard library `csv` module rather than pandas -- this
    is a simple flat export, so pulling in pandas just adds a heavy,
    slow-to-build dependency for no real benefit.
    """
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["Headline", "Source", "Date", "Link", "Description"])

    for a in articles:
        writer.writerow(
            [
                a["headline"],
                a["source"],
                a["published_display"] or a["published_date"],
                a["link"],
                a["description"],
            ]
        )

    return buffer.getvalue()
