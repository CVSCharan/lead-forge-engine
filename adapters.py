"""Platform discovery adapters (Google Search via SerpApi) for lead-forge-engine."""

from __future__ import annotations

import re
from typing import Any, Callable

import httpx

from crawler import classify_email
from query_cache import get_cached_query, make_cache_key, set_cached_query

SERPAPI_URL = "https://serpapi.com/search.json"
IG_PATH_RE = re.compile(r"https?://(?:www\.)?instagram\.com/([a-zA-Z0-9._]{2,30})(?:/|\?|$)")
IG_RESERVED = {"p", "reel", "reels", "explore", "stories", "tv", "accounts", "directory"}


def parse_serpapi_results(
    results: list[dict[str, Any]],
    profile: dict[str, Any],
    extract_fn: Callable[[str], dict[str, Any]],
    is_excluded_fn: Callable[[dict[str, Any], str, str], bool],
) -> dict[str, dict[str, Any]]:
    leads: dict[str, dict[str, Any]] = {}
    for item in results:
        title = str(item.get("title") or "").strip()
        link = str(item.get("link") or "").strip()
        snippet = str(item.get("snippet") or "").strip()
        if not title or not link:
            continue

        clean_name = re.split(r"\s*[•|·\-—]\s*Instagram|\s*\(@", title, maxsplit=1)[0].strip() or title
        if is_excluded_fn(profile, clean_name, snippet):
            continue

        combined = f"{title} {snippet} {link}"
        ex = extract_fn(combined)

        ig_match = IG_PATH_RE.search(link)
        if ig_match and ig_match.group(1).lower() not in IG_RESERVED and not ex.get("ig_handle"):
            ex["ig_handle"] = ig_match.group(1)

        if not ig_match and link not in ex["external_links"]:
            ex["external_links"] = [link, *ex["external_links"]][:15]

        dedupe_key = ex.get("ig_handle") or clean_name.lower()
        if dedupe_key in leads:
            continue

        leads[dedupe_key] = {
            "band_name": clean_name[:120],
            "source": "google_search",
            "youtube_channel_id": "",
            "yt_subs": 0,
            "last_upload_days": None,
            "email_type": classify_email(ex.get("email", "")),
            **ex,
            "_text": combined,
            "_bio_text": snippet[:500],
            "_top_videos": [],
        }
    return leads


def discover_google_search(
    client: httpx.Client,
    profile: dict[str, Any],
    api_key: str,
    extract_fn: Callable[[str], dict[str, Any]],
    is_excluded_fn: Callable[[dict[str, Any], str, str], bool],
    log: Any,
    run_id: str,
) -> dict[str, dict[str, Any]]:
    keywords: list[str] = profile.get("keywords") or []
    max_queries = min(len(keywords), int(profile.get("caps", {}).get("max_google_searches", 5)))
    merged: dict[str, dict[str, Any]] = {}

    for kw in keywords[:max_queries]:
        query = f"site:instagram.com {kw}"
        ck = make_cache_key("google_search", query)
        cached = get_cached_query(ck)
        if cached and isinstance(cached.get("organic_results"), list):
            log.info(f"[run:{run_id}] [serpapi] cache hit for '{query}'")
            organic = cached["organic_results"]
        else:
            log.info(f"[run:{run_id}] [serpapi] searching '{query}'")
            resp = client.get(
                SERPAPI_URL,
                params={"engine": "google", "q": query, "api_key": api_key, "num": 10},
                timeout=20.0,
            )
            resp.raise_for_status()
            payload = resp.json()
            organic = payload.get("organic_results", [])
            set_cached_query(ck, "google_search", {"organic_results": organic})

        batch = parse_serpapi_results(organic, profile, extract_fn, is_excluded_fn)
        for k, v in batch.items():
            merged.setdefault(k, v)

    log.info(f"[run:{run_id}] [serpapi] discovered {len(merged)} leads")
    return merged
