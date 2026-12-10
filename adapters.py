"""Platform discovery adapters (Google Search, Instagram via Apify, Google Maps) for lead-forge-engine."""

from __future__ import annotations

import re
from typing import Any, Callable

import httpx

from crawler import classify_email
from query_cache import get_cached_query, make_cache_key, set_cached_query

SERPAPI_URL = "https://serpapi.com/search.json"
APIFY_IG_URL = "https://api.apify.com/v2/acts/apify~instagram-hashtag-scraper/run-sync-get-dataset-items"
IG_PATH_RE = re.compile(r"https?://(?:www\.)?instagram\.com/([a-zA-Z0-9._]{2,30})(?:/|\?|$)")
IG_RESERVED = {"p", "reel", "reels", "explore", "stories", "tv", "accounts", "directory"}


def _build_lead(
    *,
    name: str,
    source: str,
    ex: dict[str, Any],
    text: str,
    bio_text: str,
) -> dict[str, Any]:
    return {
        "band_name": name[:120],
        "source": source,
        "youtube_channel_id": "",
        "yt_subs": 0,
        "last_upload_days": None,
        "email_type": classify_email(ex.get("email", "")),
        **ex,
        "_text": text,
        "_bio_text": bio_text[:500],
        "_top_videos": [],
    }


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

        leads[dedupe_key] = _build_lead(
            name=clean_name,
            source="google_search",
            ex=ex,
            text=combined,
            bio_text=snippet,
        )
    return leads


def parse_apify_instagram_items(
    items: list[dict[str, Any]],
    profile: dict[str, Any],
    extract_fn: Callable[[str], dict[str, Any]],
    is_excluded_fn: Callable[[dict[str, Any], str, str], bool],
) -> dict[str, dict[str, Any]]:
    leads: dict[str, dict[str, Any]] = {}
    for item in items:
        username = str(item.get("ownerUsername") or item.get("username") or "").strip().lstrip("@")
        full_name = str(item.get("ownerFullName") or item.get("fullName") or username).strip()
        caption = str(item.get("caption") or item.get("biography") or "").strip()
        ext_url = str(item.get("externalUrl") or "").strip()
        if not username and not full_name:
            continue
        if is_excluded_fn(profile, full_name, caption):
            continue

        combined = f"{full_name} @{username} {caption} {ext_url}"
        ex = extract_fn(combined)
        if username and not ex.get("ig_handle"):
            ex["ig_handle"] = username
        if ext_url and ext_url not in ex["external_links"]:
            ex["external_links"] = [ext_url, *ex["external_links"]][:15]

        dedupe_key = ex.get("ig_handle") or full_name.lower()
        if dedupe_key not in leads:
            leads[dedupe_key] = _build_lead(
                name=full_name or username,
                source="instagram",
                ex=ex,
                text=combined,
                bio_text=caption,
            )
    return leads


def discover_instagram_apify(
    client: httpx.Client,
    profile: dict[str, Any],
    token: str,
    extract_fn: Callable[[str], dict[str, Any]],
    is_excluded_fn: Callable[[dict[str, Any], str, str], bool],
    log: Any,
    run_id: str,
) -> dict[str, dict[str, Any]]:
    hashtags = [h.lstrip("#").strip() for h in (profile.get("hashtags") or []) if h.strip()]
    if not hashtags:
        return {}
    limit = int(profile.get("caps", {}).get("max_apify_profiles", 30))
    ck = make_cache_key("instagram", ",".join(sorted(hashtags)))
    cached = get_cached_query(ck)
    if cached and isinstance(cached.get("items"), list):
        log.info(f"[run:{run_id}] [apify] cache hit for hashtags={hashtags}")
        items = cached["items"]
    else:
        log.info(f"[run:{run_id}] [apify] scraping hashtags={hashtags[:5]} limit={limit}")
        resp = client.post(
            APIFY_IG_URL,
            params={"token": token},
            json={"hashtags": hashtags[:5], "resultsLimit": limit},
            timeout=60.0,
        )
        resp.raise_for_status()
        items = resp.json() if isinstance(resp.json(), list) else []
        set_cached_query(ck, "instagram", {"items": items[:limit]})

    leads = parse_apify_instagram_items(items, profile, extract_fn, is_excluded_fn)
    log.info(f"[run:{run_id}] [apify] discovered {len(leads)} leads")
    return leads


def parse_google_maps_results(
    results: list[dict[str, Any]],
    profile: dict[str, Any],
    extract_fn: Callable[[str], dict[str, Any]],
    is_excluded_fn: Callable[[dict[str, Any], str, str], bool],
) -> dict[str, dict[str, Any]]:
    leads: dict[str, dict[str, Any]] = {}
    for item in results:
        title = str(item.get("title") or "").strip()
        address = str(item.get("address") or "").strip()
        phone = str(item.get("phone") or "").strip()
        website = str(item.get("website") or "").strip()
        category = str(item.get("type") or "").strip()
        if not title:
            continue
        if is_excluded_fn(profile, title, f"{category} {address}"):
            continue

        combined = f"{title} {category} {address} {phone} {website}"
        ex = extract_fn(combined)
        if website and website not in ex["external_links"]:
            ex["external_links"] = [website, *ex["external_links"]][:15]
        if phone and not ex.get("whatsapp"):
            ex["whatsapp"] = re.sub(r"[^\d+]", "", phone)[:16]

        dedupe_key = ex.get("ig_handle") or title.lower()
        if dedupe_key not in leads:
            leads[dedupe_key] = _build_lead(
                name=title,
                source="google_maps",
                ex=ex,
                text=combined,
                bio_text=f"{category} · {address}".strip(" ·"),
            )
    return leads


def discover_google_maps(
    client: httpx.Client,
    profile: dict[str, Any],
    api_key: str,
    extract_fn: Callable[[str], dict[str, Any]],
    is_excluded_fn: Callable[[dict[str, Any], str, str], bool],
    log: Any,
    run_id: str,
) -> dict[str, dict[str, Any]]:
    keywords: list[str] = profile.get("keywords") or []
    city = str((profile.get("location") or {}).get("city") or "").strip()
    max_queries = min(len(keywords), int(profile.get("caps", {}).get("max_google_searches", 5)))
    merged: dict[str, dict[str, Any]] = {}

    for kw in keywords[:max_queries]:
        query = f"{kw} {city}".strip()
        ck = make_cache_key("google_maps", query)
        cached = get_cached_query(ck)
        if cached and isinstance(cached.get("local_results"), list):
            log.info(f"[run:{run_id}] [gmaps] cache hit for '{query}'")
            local_results = cached["local_results"]
        else:
            log.info(f"[run:{run_id}] [gmaps] searching '{query}'")
            resp = client.get(
                SERPAPI_URL,
                params={"engine": "google_maps", "q": query, "type": "search", "api_key": api_key},
                timeout=20.0,
            )
            resp.raise_for_status()
            payload = resp.json()
            local_results = payload.get("local_results", [])
            set_cached_query(ck, "google_maps", {"local_results": local_results})

        batch = parse_google_maps_results(local_results, profile, extract_fn, is_excluded_fn)
        for k, v in batch.items():
            merged.setdefault(k, v)

    log.info(f"[run:{run_id}] [gmaps] discovered {len(merged)} leads")
    return merged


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
