#!/usr/bin/env python3
"""
Phase 1 YouTube discovery worker.
Usage (macOS / zsh):
  export YOUTUBE_API_KEY="AIza..."
  lead-forge-engine/.venv/bin/python lead-forge-engine/run_discovery.py --profile docs/lead-forge/schemas/examples/music-bands-hyderabad.json --dry-run
  lead-forge-engine/.venv/bin/python lead-forge-engine/run_discovery.py --profile docs/lead-forge/schemas/examples/music-bands-hyderabad.json --out lead-forge-engine/leads.csv
"""
import argparse
import csv
import json
import os
import random
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import httpx
try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent / ".env")
except ImportError:
    pass
from adapters import discover_google_maps, discover_google_search, discover_instagram_apify
from crawler import audit_website, classify_email, crawl_bio_links, pick_website_url
from logger import get_logger

YT = "https://www.googleapis.com/youtube/v3"
log, RUN_ID = get_logger()


@dataclass
class Quota:
    limit: int = 10000
    used: int = 0

    def spend(self, units: int, label: str) -> None:
        self.used += units
        log.info(f"  [quota] +{units:>4} ({label})  total={self.used}/{self.limit}")
        if self.used > self.limit:
            raise RuntimeError(f"YouTube quota exceeded: {self.used}/{self.limit}")


def load_profile(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        p = json.load(f)
    req = [
        "version", "niche_id", "keywords", "platforms", "caps",
        "qualification_rubric", "budget_signal_rules", "theme_presets",
    ]
    missing = [k for k in req if k not in p]
    if missing:
        sys.exit(f"FAIL: missing required keys {missing}")

    w = p["qualification_rubric"]["weights"]
    if sum(w.values()) != 100:
        sys.exit(f"FAIL: weights sum to {sum(w.values())}, must be 100 -> {w}")

    rb = p["qualification_rubric"]["reach_band"]
    if rb["min"] > rb["max"]:
        sys.exit(f"FAIL: reach_band.min {rb['min']} > max {rb['max']}")

    if p["platforms"]["youtube"] and p["caps"]["max_youtube_searches"] < 1:
        sys.exit("FAIL: youtube enabled but max_youtube_searches < 1")

    return p


IG_RE = re.compile(r"instagram\.com/([A-Za-z0-9_.]{2,30})", re.I)
IG_SKIP = {"p", "reel", "reels", "explore", "tv", "stories", "accounts", "share"}
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
WA_RE = re.compile(r"(?:wa\.me/|whatsapp\.com/send\?phone=)(\+?\d{8,15})", re.I)
LINK_RE = re.compile(r"https?://[^\s)\"']+", re.I)
BIO_HOSTS = ("linktr.ee", "beacons.ai", "bio.link", "linkin.bio", "taplink.cc")


def extract(desc: str) -> dict:
    desc = desc or ""
    ig = next((h.lower().rstrip(".") for h in IG_RE.findall(desc) if h.lower() not in IG_SKIP), None)
    email = next((e.lower() for e in EMAIL_RE.findall(desc) if not e.lower().endswith((".png", ".jpg"))), None)
    wa = WA_RE.search(desc)
    links = LINK_RE.findall(desc)
    return {
        "ig_handle": ig,
        "email": email,
        "whatsapp": wa.group(1) if wa else None,
        "external_links": links[:10],
        "has_link_in_bio": any(h in l for l in links for h in BIO_HOSTS),
    }


def signals(profile: dict, text: str, links: list[str]) -> tuple[list[str], int]:
    """Return (fired_signal_names, capped_budget_points)."""
    fired, pts = [], 0
    for rule in profile["budget_signal_rules"]:
        pat, d = rule["pattern"], rule["detect"]
        hit = False
        if d == "regex":
            hit = re.search(pat, text, re.I) is not None
        elif d == "domain_match":
            hit = re.search(pat, " ".join(links), re.I) is not None
        elif d == "link_exists":
            hit = any(re.search(pat, u, re.I) for u in links)
        if hit:
            fired.append(rule["signal"])
            pts += rule["points"]
    cap = profile["qualification_rubric"]["weights"]["budget_signal"]
    return fired, min(cap, pts)


def is_excluded(profile: dict, title: str, desc: str) -> bool:
    excludes = [w.lower() for w in profile.get("exclude_keywords", []) if w]
    if not excludes:
        return False
    haystack = f"{title} {desc}".lower()
    return any(re.search(rf"\b{re.escape(w)}\b", haystack) for w in excludes)


def score(profile: dict, lead: dict) -> tuple[int, list[str]]:
    w = profile["qualification_rubric"]["weights"]
    rb = profile["qualification_rubric"]["reach_band"]
    subs = lead.get("yt_subs") or 0

    reachability = w["reachability"] if (lead["email"] or lead["whatsapp"] or lead["ig_handle"]) else 0
    activity = w["activity"] if lead.get("last_upload_days", 999) <= profile["qualification_rubric"].get("active_within_days", 60) else 0
    website_gap = w["website_gap"] if lead.get("website_status") in ("none", "link_in_bio_only", "needs_improvement") else 0
    reach_band = w["reach_band"] if rb["min"] <= subs <= rb["max"] else 0
    fired, budget = signals(profile, lead["_text"], lead["external_links"])
    total = min(100, reachability + activity + website_gap + reach_band + budget)
    return total, fired


def days_since(iso_ts: str | None) -> int:
    if not iso_ts:
        return 999
    dt = datetime.fromisoformat(iso_ts.replace("Z", "+00:00"))
    return max(0, (datetime.now(timezone.utc) - dt).days)


def yt(client: httpx.Client, key: str, path: str, max_retries: int = 3, **params) -> dict:
    params["key"] = key
    for attempt in range(max_retries + 1):
        try:
            r = client.get(f"{YT}/{path}", params=params, timeout=30)
        except httpx.RequestError as exc:
            if attempt == max_retries:
                log.error(f"FAIL {path} network error: {exc}")
                sys.exit(f"FAIL {path} network error: {exc}")
            delay = (2 ** attempt) + random.uniform(0, 1)
            log.warning(f"Retry {attempt + 1}/{max_retries} {path} after network error ({delay:.2f}s)")
            time.sleep(delay)
            continue

        if r.status_code in (429, 500, 502, 503, 504) and attempt < max_retries:
            delay = (2 ** attempt) + random.uniform(0, 1)
            log.warning(f"Retry {attempt + 1}/{max_retries} {path} HTTP {r.status_code} ({delay:.2f}s)")
            time.sleep(delay)
            continue

        if r.status_code == 404 and path == "playlistItems":
            log.warning(f"Skipping channel with no public uploads playlist ({params.get('playlistId')})")
            return {"items": []}

        if r.status_code != 200:
            log.error(f"FAIL {path} {r.status_code}: {r.text[:400]}")
            sys.exit(f"FAIL {path} {r.status_code}: {r.text[:400]}")
        return r.json()
    sys.exit(f"FAIL {path}: exhausted retries")


def run(profile: dict, key: str | None, dry_run: bool) -> tuple[list[dict], int]:
    q = Quota()
    platforms = profile.get("platforms") or {}
    use_yt = bool(platforms.get("youtube", True))
    use_serp = bool(platforms.get("google_search", False))
    use_ig = bool(platforms.get("ig_hashtag", False))
    use_maps = bool(platforms.get("google_maps", False))
    serp_key = os.environ.get("SERPAPI_API_KEY", "").strip()
    apify_token = os.environ.get("APIFY_API_TOKEN", "").strip()

    max_searches = profile["caps"]["max_youtube_searches"]
    keywords = profile["keywords"][:max_searches]
    if use_yt:
        log.info(f"[run:{RUN_ID}] [plan] YouTube: {len(keywords)} searches x 100u = {len(keywords) * 100}u of {q.limit}")
    if use_serp:
        serp_cap = min(len(profile["keywords"]), int(profile["caps"].get("max_google_searches", 5)))
        log.info(f"[run:{RUN_ID}] [plan] Google Search (SerpApi): {serp_cap} queries")
    if use_ig:
        log.info(f"[run:{RUN_ID}] [plan] Instagram (Apify): {len(profile.get('hashtags') or [])} hashtags")
    if use_maps:
        maps_cap = min(len(profile["keywords"]), int(profile["caps"].get("max_google_searches", 5)))
        log.info(f"[run:{RUN_ID}] [plan] Google Maps (SerpApi): {maps_cap} queries")
    if dry_run:
        log.info(f"[run:{RUN_ID}] [dry-run] stopping before any API call")
        return [], 0

    if use_yt and not key:
        sys.exit("FAIL: YOUTUBE_API_KEY not set")

    leads: dict[str, dict] = {}
    excluded_count = 0
    with httpx.Client() as c:
        if use_yt and key:
            channel_ids: list[str] = []
            for kw in keywords:
                q.spend(100, f"search:{kw}")
                data = yt(c, key, "search", part="snippet", q=kw, type="channel", maxResults=50, regionCode="IN")
                channel_ids += [
                    i["id"]["channelId"] for i in data.get("items", []) if i.get("id", {}).get("channelId")
                ]
            channel_ids = list(dict.fromkeys(channel_ids))
            log.info(f"[run:{RUN_ID}] [plan] {len(channel_ids)} unique channels")

            channels = []
            for i in range(0, len(channel_ids), 50):
                q.spend(1, "channels.list")
                channels += yt(
                    c, key, "channels", part="snippet,contentDetails,statistics", id=",".join(channel_ids[i:i + 50]), maxResults=50
                ).get("items", [])

            for ch in channels:
                name = ch["snippet"]["title"]
                ch_desc = ch["snippet"].get("description") or ""
                if is_excluded(profile, name, ch_desc):
                    excluded_count += 1
                    continue

                uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]
                q.spend(1, f"playlistItems:{ch['id']}")
                pl = yt(c, key, "playlistItems", part="snippet,contentDetails", playlistId=uploads, maxResults=10)
                items = pl.get("items", [])
                vids = [i["contentDetails"]["videoId"] for i in items if i.get("contentDetails", {}).get("videoId")]
                if not vids:
                    continue
                q.spend(1, f"videos.list:{ch['id']}")
                vd = yt(c, key, "videos", part="snippet", id=",".join(vids), maxResults=50)
                v_items = vd.get("items", [])
                text = " ".join((v["snippet"].get("description") or "") for v in v_items) + " " + ch_desc
                ex = extract(text)

                # Store raw channel bundle; crawl/audit runs in parallel below
                key_ = ex["ig_handle"] or name.lower().strip()
                if key_ not in leads:
                    newest_ts = items[0].get("snippet", {}).get("publishedAt")
                    top_videos = [
                        {"id": v["id"], "title": v["snippet"].get("title", "")}
                        for v in v_items[:3]
                        if v.get("id")
                    ]
                    leads[key_] = {
                        "band_name": name,
                        "source": "youtube",
                        "youtube_channel_id": ch["id"],
                        "yt_subs": int(ch["statistics"].get("subscriberCount", 0) or 0),
                        "last_upload_days": days_since(newest_ts),
                        "email_type": classify_email(ex["email"]),
                        **ex,
                        "_text": text,
                        "_bio_text": ch_desc[:500],
                        "_top_videos": top_videos,
                    }

        if use_serp:
            if serp_key:
                serp_leads = discover_google_search(c, profile, serp_key, extract, is_excluded, log, RUN_ID)
                for k, v in serp_leads.items():
                    leads.setdefault(k, v)
            else:
                log.info(f"[run:{RUN_ID}] [serpapi] SERPAPI_API_KEY not set — skipping Google Search")

        if use_ig:
            if apify_token:
                ig_leads = discover_instagram_apify(c, profile, apify_token, extract, is_excluded, log, RUN_ID)
                for k, v in ig_leads.items():
                    leads.setdefault(k, v)
            else:
                log.info(f"[run:{RUN_ID}] [apify] APIFY_API_TOKEN not set — skipping Instagram")

        if use_maps:
            if serp_key:
                maps_leads = discover_google_maps(c, profile, serp_key, extract, is_excluded, log, RUN_ID)
                for k, v in maps_leads.items():
                    leads.setdefault(k, v)
            else:
                log.info(f"[run:{RUN_ID}] [gmaps] SERPAPI_API_KEY not set — skipping Google Maps")

        def enrich_one(lead: dict) -> dict:
            with httpx.Client(timeout=8.0, follow_redirects=True) as wc:
                custom_url, bio_url = pick_website_url(lead["external_links"])
                if bio_url and not custom_url:
                    bio_links = crawl_bio_links(wc, bio_url)
                    if bio_links:
                        lead["external_links"] = list(dict.fromkeys(lead["external_links"] + bio_links))[:15]
                        custom_url, _ = pick_website_url(lead["external_links"])

                website_audit = None
                if custom_url:
                    website_audit = audit_website(wc, custom_url)
                    if not website_audit["reachable"] or len(website_audit["issues"]) >= 1:
                        website_status = "needs_improvement"
                        pitch_angle = "upgrade_site"
                    else:
                        website_status = "good"
                        pitch_angle = "low_priority"
                elif bio_url or lead["has_link_in_bio"]:
                    website_status = "link_in_bio_only"
                    pitch_angle = "new_site"
                else:
                    website_status = "none"
                    pitch_angle = "new_site"

                lead["website_url"] = custom_url or bio_url or ""
                lead["website_status"] = website_status
                lead["pitch_angle"] = pitch_angle
                total_score, fired = score(profile, lead)
                lead["qualification_score"] = total_score
                lead["fired_signals"] = "|".join(fired)
                lead["enrichment_json"] = json.dumps(
                    {
                        "bio_text": lead.pop("_bio_text", ""),
                        "top_videos": lead.pop("_top_videos", []),
                        "website_audit": website_audit,
                        "external_links": lead["external_links"],
                    },
                    ensure_ascii=False,
                )
                return lead

        with ThreadPoolExecutor(max_workers=8) as pool:
            enriched = list(pool.map(enrich_one, leads.values()))
        log.info(f"[run:{RUN_ID}] [filter] excluded={excluded_count} kept={len(enriched)}")
        return enriched, q.used
    return list(leads.values()), q.used


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", required=True)
    ap.add_argument("--out", default="leads.csv")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--min-score", type=int, default=None)
    ap.add_argument("--sync-supabase", action="store_true", help="Upsert leads and scrape run directly to Supabase")
    a = ap.parse_args()

    profile = load_profile(a.profile)
    key = os.environ.get("YOUTUBE_API_KEY")
    leads, quota_used = run(profile, key, a.dry_run)
    threshold = a.min_score or profile["qualification_rubric"]["min_score_to_enrich"]
    leads.sort(key=lambda x: x["qualification_score"], reverse=True)

    cols = [
        "band_name", "ig_handle", "email", "email_type", "whatsapp", "yt_subs",
        "last_upload_days", "has_link_in_bio", "website_url", "website_status",
        "pitch_angle", "fired_signals", "qualification_score", "youtube_channel_id",
        "source", "enrichment_json",
    ]
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for l in leads:
            w.writerow(l)

    n = len(leads)
    ok = sum(1 for l in leads if l["qualification_score"] >= threshold)
    reachable = sum(1 for l in leads if l["email"] or l["whatsapp"] or l["ig_handle"])
    print(f"\n[done] {n} unique leads -> {a.out}")
    print(f"  reachable contact : {reachable}")
    print(f"  score >= {threshold}   : {ok}")
    print(f"  quota used        : {quota_used}")

    if a.sync_supabase and not a.dry_run:
        from supabase_sync import sync_to_supabase

        synced = sync_to_supabase(
            leads,
            run_id=RUN_ID,
            niche_id=str(profile.get("niche_id") or "custom"),
            display_name=str(profile.get("display_name") or "Custom Niche"),
            city=str((profile.get("location") or {}).get("city") or ""),
            mode="live",
            platforms=profile.get("platforms") or {},
            keywords=profile.get("keywords") or [],
            quota_used=quota_used,
        )
        print(f"  synced supabase   : {synced}")


if __name__ == "__main__":
    main()
