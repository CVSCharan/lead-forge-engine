"""Shared Supabase REST sync helper for lead-forge-engine CLI and HTTP worker."""

from __future__ import annotations

import json
import os
import re
import uuid
from typing import Any

import httpx


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return slug[:60] or "lead"


def normalize_run_uuid(run_id: str) -> str:
    try:
        return str(uuid.UUID(str(run_id)))
    except (ValueError, AttributeError):
        return str(uuid.uuid4())


def _parse_signals(raw: Any) -> list[str]:
    if isinstance(raw, list):
        return [str(s) for s in raw if s]
    if not isinstance(raw, str) or not raw.strip():
        return []
    text = raw.strip()
    if text.startswith("["):
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                return [str(s) for s in parsed if s]
        except json.JSONDecodeError:
            pass
    return [s.strip() for s in text.split("|") if s.strip()]


def sync_to_supabase(
    rows: list[dict[str, Any]],
    *,
    run_id: str,
    niche_id: str,
    display_name: str,
    city: str,
    mode: str,
    platforms: dict[str, Any],
    keywords: list[str],
    quota_used: int,
) -> int:
    """Upserts discovered leads and records the scrape run in Supabase REST."""
    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    key = (os.getenv("SUPABASE_SECRET_KEY") or os.getenv("SUPABASE_SERVICE_ROLE_KEY") or "").strip()
    if not url or not key:
        return 0

    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }

    lead_payloads: list[dict[str, Any]] = []
    for row in rows:
        name = str(row.get("band_name") or row.get("name") or "").strip()
        if not name:
            continue
        yt_id = str(row.get("youtube_channel_id") or "").strip()
        slug = slugify(f"{name}-{yt_id[-6:]}" if yt_id else name)
        enrichment = row.get("enrichment_json")
        if isinstance(enrichment, str) and enrichment.strip():
            try:
                raw_payload = json.loads(enrichment)
            except json.JSONDecodeError:
                raw_payload = {}
        elif isinstance(enrichment, dict):
            raw_payload = enrichment
        else:
            raw_payload = {}

        last_days = row.get("last_upload_days")
        normalized_id = normalize_run_uuid(run_id)
        lead_payloads.append(
            {
                "id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"lead-forge:{slug}")),
                "run_id": normalized_id,
                "slug": slug,
                "niche_id": niche_id,
                "niche_profile_version": "1.0.0",
                "source_platform": str(row.get("source") or "youtube"),
                "source_query": keywords[0] if keywords else niche_id,
                "name": name,
                "youtube_channel_id": yt_id or None,
                "youtube_subscribers": int(row.get("yt_subs") or 0),
                "instagram_handle": str(row.get("ig_handle") or "").strip() or None,
                "email": str(row.get("email") or "").strip() or None,
                "email_type": str(row.get("email_type") or "").strip() or None,
                "whatsapp": str(row.get("whatsapp") or "").strip() or None,
                "has_custom_website": str(row.get("has_link_in_bio") or "").lower() != "true",
                "website_url": str(row.get("website_url") or "").strip() or None,
                "website_status": str(row.get("website_status") or "").strip() or None,
                "pitch_angle": str(row.get("pitch_angle") or "").strip() or None,
                "last_active_days": int(last_days) if last_days not in (None, "") else None,
                "fired_signals": _parse_signals(row.get("fired_signals")),
                "qualification_score": int(row.get("qualification_score") or 0),
                "raw_payload": raw_payload,
            }
        )

    reachable = sum(1 for r in rows if r.get("email") or r.get("whatsapp") or r.get("ig_handle"))
    normalized_id = normalize_run_uuid(run_id)
    with httpx.Client(timeout=30.0) as client:
        run_resp = client.post(
            f"{url}/rest/v1/scrape_runs",
            headers={**headers, "Prefer": "return=minimal"},
            json={
                "id": normalized_id,
                "niche_id": niche_id,
                "display_name": display_name,
                "city": city,
                "mode": mode,
                "platforms": platforms,
                "keywords": keywords,
                "leads_found": len(lead_payloads),
                "reachable_count": reachable,
                "quota_used": quota_used,
                "status": "completed",
            },
        )
        run_resp.raise_for_status()

        if lead_payloads:
            resp = client.post(
                f"{url}/rest/v1/leads?on_conflict=slug",
                headers={**headers, "Prefer": "resolution=merge-duplicates,return=minimal"},
                json=lead_payloads,
            )
            resp.raise_for_status()

    return len(lead_payloads)
