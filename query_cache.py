"""Query cache helper backed by Supabase REST (query_cache) with local JSON fallback."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx

CACHE_FILE = Path(__file__).resolve().parent / "data" / "query-cache.json"


def make_cache_key(platform: str, query: str) -> str:
    digest = hashlib.sha256(f"{platform}:{query.strip().lower()}".encode("utf-8")).hexdigest()[:24]
    return f"{platform}:{digest}"


def _supabase_creds() -> tuple[str, str] | None:
    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    key = (os.getenv("SUPABASE_SECRET_KEY") or os.getenv("SUPABASE_SERVICE_ROLE_KEY") or "").strip()
    if not url or not key:
        return None
    return url, key


def _is_fresh(fetched_at: str, ttl_hours: int) -> bool:
    try:
        dt = datetime.fromisoformat(fetched_at.replace("Z", "+00:00"))
        return datetime.now(timezone.utc) - dt < timedelta(hours=ttl_hours)
    except ValueError:
        return False


def get_cached_query(cache_key: str) -> dict[str, Any] | None:
    creds = _supabase_creds()
    if creds:
        url, key = creds
        try:
            with httpx.Client(timeout=8.0) as client:
                res = client.get(
                    f"{url}/rest/v1/query_cache",
                    headers={"apikey": key, "Authorization": f"Bearer {key}"},
                    params={"cache_key": f"eq.{cache_key}", "select": "response_summary,fetched_at,ttl_hours"},
                )
                if res.is_success:
                    rows = res.json()
                    if rows and _is_fresh(rows[0].get("fetched_at", ""), int(rows[0].get("ttl_hours") or 168)):
                        return rows[0].get("response_summary")
        except Exception:
            pass

    if CACHE_FILE.exists():
        try:
            data = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
            entry = data.get(cache_key)
            if entry and _is_fresh(entry.get("fetched_at", ""), int(entry.get("ttl_hours") or 168)):
                return entry.get("response_summary")
        except Exception:
            pass
    return None


def set_cached_query(cache_key: str, platform: str, summary: dict[str, Any], ttl_hours: int = 168) -> None:
    now_iso = datetime.now(timezone.utc).isoformat()
    creds = _supabase_creds()
    if creds:
        url, key = creds
        try:
            with httpx.Client(timeout=8.0) as client:
                client.post(
                    f"{url}/rest/v1/query_cache?on_conflict=cache_key",
                    headers={
                        "apikey": key,
                        "Authorization": f"Bearer {key}",
                        "Content-Type": "application/json",
                        "Prefer": "resolution=merge-duplicates,return=minimal",
                    },
                    json={
                        "cache_key": cache_key,
                        "platform": platform,
                        "response_summary": summary,
                        "fetched_at": now_iso,
                        "ttl_hours": ttl_hours,
                    },
                )
        except Exception:
            pass

    try:
        CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        existing: dict[str, Any] = {}
        if CACHE_FILE.exists():
            existing = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        existing[cache_key] = {
            "platform": platform,
            "response_summary": summary,
            "fetched_at": now_iso,
            "ttl_hours": ttl_hours,
        }
        CACHE_FILE.write_text(json.dumps(existing, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass
