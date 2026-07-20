"""
rss_sources.py
--------------
Central registry of every RSS feed KPNews knows how to read.

Adding a new source later is a one-line change: append an entry to
SOURCES with a unique key, its feed URL, a human-readable display
name, and a default category to fall back on when the feed itself
doesn't specify one.
"""

from typing import TypedDict


class SourceConfig(TypedDict):
    name: str
    url: str
    category: str


# Keys are the canonical "source id" used throughout the API
# (?source=google_technology, etc).
#
# NOTE on Reuters: Reuters retired its public RSS feeds in 2020 and has
# no official replacement. The widely-used, reliable workaround is a
# Google News query scoped to reuters.com via `allinurl:`, which returns
# live Reuters headlines in standard RSS format. Source/link fields
# still point at the original reuters.com articles.
SOURCES: dict[str, SourceConfig] = {
    # ---- Google News (official topic feeds) ----
    "google_technology": {
        "name": "Google News",
        "url": "https://news.google.com/rss/headlines/section/topic/TECHNOLOGY?hl=en-US&gl=US&ceid=US:en",
        "category": "Technology",
    },
    "google_business": {
        "name": "Google News",
        "url": "https://news.google.com/rss/headlines/section/topic/BUSINESS?hl=en-US&gl=US&ceid=US:en",
        "category": "Business",
    },
    "google_sports": {
        "name": "Google News",
        "url": "https://news.google.com/rss/headlines/section/topic/SPORTS?hl=en-US&gl=US&ceid=US:en",
        "category": "Sports",
    },
    "google_science": {
        "name": "Google News",
        "url": "https://news.google.com/rss/headlines/section/topic/SCIENCE?hl=en-US&gl=US&ceid=US:en",
        "category": "Science",
    },
    "google_health": {
        "name": "Google News",
        "url": "https://news.google.com/rss/headlines/section/topic/HEALTH?hl=en-US&gl=US&ceid=US:en",
        "category": "Health",
    },
    "google_entertainment": {
        "name": "Google News",
        "url": "https://news.google.com/rss/headlines/section/topic/ENTERTAINMENT?hl=en-US&gl=US&ceid=US:en",
        "category": "Entertainment",
    },
    "google_world": {
        "name": "Google News",
        "url": "https://news.google.com/rss/headlines/section/topic/WORLD?hl=en-US&gl=US&ceid=US:en",
        "category": "World",
    },

    # ---- BBC News (official feeds, feeds.bbci.co.uk) ----
    "bbc_world": {
        "name": "BBC News",
        "url": "https://feeds.bbci.co.uk/news/world/rss.xml",
        "category": "World",
    },
    "bbc_technology": {
        "name": "BBC News",
        "url": "https://feeds.bbci.co.uk/news/technology/rss.xml",
        "category": "Technology",
    },
    "bbc_business": {
        "name": "BBC News",
        "url": "https://feeds.bbci.co.uk/news/business/rss.xml",
        "category": "Business",
    },
    "bbc_science": {
        "name": "BBC News",
        "url": "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml",
        "category": "Science",
    },
    "bbc_entertainment": {
        "name": "BBC News",
        "url": "https://feeds.bbci.co.uk/news/entertainment_and_arts/rss.xml",
        "category": "Entertainment",
    },

    # ---- Reuters (via Google News, scoped to reuters.com -- see note above) ----
    "reuters_world": {
        "name": "Reuters",
        "url": "https://news.google.com/rss/search?q=when:24h+allinurl:reuters.com&hl=en-US&gl=US&ceid=US:en",
        "category": "World",
    },
    "reuters_business": {
        "name": "Reuters",
        "url": "https://news.google.com/rss/search?q=when:24h+allinurl:reuters.com/business&hl=en-US&gl=US&ceid=US:en",
        "category": "Business",
    },
    "reuters_technology": {
        "name": "Reuters",
        "url": "https://news.google.com/rss/search?q=when:24h+allinurl:reuters.com/technology&hl=en-US&gl=US&ceid=US:en",
        "category": "Technology",
    },

    # ---- TechCrunch (official WordPress feed) ----
    "techcrunch": {
        "name": "TechCrunch",
        "url": "https://techcrunch.com/feed/",
        "category": "Technology",
    },

    # ---- Bonus source (not in the original request, kept as an example
    # of how easily a new feed can be added) ----
    "hacker_news": {
        "name": "Hacker News",
        "url": "https://news.ycombinator.com/rss",
        "category": "Technology",
    },
}

# Categories exposed to the frontend's filter chips, in display order.
CATEGORIES: list[str] = [
    "Technology",
    "Business",
    "Sports",
    "Science",
    "Health",
    "Entertainment",
    "World",
]


def all_source_ids() -> list[str]:
    return list(SOURCES.keys())


def source_display_names() -> dict[str, str]:
    """id -> 'Display Name' for populating the frontend's source dropdown."""
    return {sid: cfg["name"] for sid, cfg in SOURCES.items()}
