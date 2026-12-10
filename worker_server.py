"""HTTP worker server exposing lead-forge-engine for n8n and remote triggers."""

from __future__ import annotations

import csv
import hmac
import json
import os
import re
import subprocess
import sys
import tempfile
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")

ENGINE_DIR = Path(__file__).resolve().parent


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return slug[:60] or "lead"


def _sync_to_supabase(
    csv_rows: list[dict[str, str]],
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
    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    key = (os.getenv("SUPABASE_SECRET_KEY") or os.getenv("SUPABASE_SERVICE_ROLE_KEY") or "").strip()
    if not url or not key:
        return 0

    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }

    lead_payloads = []
    for row in csv_rows:
        name = (row.get("band_name") or row.get("name") or "").strip()
        if not name:
            continue
        yt_id = (row.get("youtube_channel_id") or "").strip()
        slug = _slugify(f"{name}-{yt_id[-6:]}" if yt_id else name)
        lead_payloads.append(
            {
                "slug": slug,
                "niche_id": niche_id,
                "name": name,
                "city": city,
                "youtube_channel_id": yt_id or None,
                "youtube_subscribers": int(row.get("yt_subs") or 0),
                "instagram_handle": (row.get("ig_handle") or "").strip() or None,
                "email": (row.get("email") or "").strip() or None,
                "email_type": (row.get("email_type") or "").strip() or None,
                "whatsapp": (row.get("whatsapp") or "").strip() or None,
                "has_custom_website": (row.get("has_link_in_bio") or "").lower() != "true",
                "website_url": (row.get("website_url") or "").strip() or None,
                "website_status": (row.get("website_status") or "").strip() or None,
                "pitch_angle": (row.get("pitch_angle") or "").strip() or None,
                "last_active_days": int(row["last_upload_days"]) if row.get("last_upload_days") else None,
                "fired_signals": json.loads(row["fired_signals"]) if row.get("fired_signals") else [],
                "qualification_score": int(row.get("qualification_score") or 0),
                "raw_payload": json.loads(row["enrichment_json"]) if row.get("enrichment_json") else {},
            }
        )

    reachable = sum(1 for r in csv_rows if r.get("email") or r.get("whatsapp") or r.get("ig_handle"))
    with httpx.Client(timeout=30.0) as client:
        if lead_payloads:
            resp = client.post(
                f"{url}/rest/v1/leads?on_conflict=slug",
                headers={**headers, "Prefer": "resolution=merge-duplicates,return=minimal"},
                json=lead_payloads,
            )
            resp.raise_for_status()

        run_resp = client.post(
            f"{url}/rest/v1/scrape_runs",
            headers={**headers, "Prefer": "return=minimal"},
            json={
                "id": run_id,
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

    return len(lead_payloads)


class WorkerHandler(BaseHTTPRequestHandler):
    """Handles /health and authenticated /scrape requests."""

    def _send_json(self, status: int, body: dict[str, Any]) -> None:
        raw = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:  # noqa: N802
        if self.path.rstrip("/") == "/health":
            self._send_json(200, {"ok": True, "service": "lead-forge-engine"})
            return
        self._send_json(404, {"ok": False, "error": "Not found"})

    def do_POST(self) -> None:  # noqa: N802
        if self.path.rstrip("/") != "/scrape":
            self._send_json(404, {"ok": False, "error": "Not found"})
            return

        secret = os.getenv("WORKER_SHARED_SECRET", "").strip()
        if secret:
            auth = self.headers.get("Authorization", "")
            expected = f"Bearer {secret}"
            if not hmac.compare_digest(auth, expected):
                self._send_json(401, {"ok": False, "error": "Unauthorized"})
                return

        try:
            length = int(self.headers.get("Content-Length") or "0")
            payload = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        except (ValueError, json.JSONDecodeError):
            self._send_json(400, {"ok": False, "error": "Invalid JSON body"})
            return

        profile = payload.get("profile")
        if not isinstance(profile, dict):
            self._send_json(400, {"ok": False, "error": "Missing profile object"})
            return

        run_id = str(payload.get("run_id") or uuid.uuid4())
        dry_run = bool(payload.get("dryRun", False))

        tmp_profile: Path | None = None
        tmp_csv: Path | None = None
        try:
            with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as fp:
                json.dump(profile, fp, indent=2)
                tmp_profile = Path(fp.name)

            with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8") as cp:
                tmp_csv = Path(cp.name)

            cmd = [
                sys.executable,
                str(ENGINE_DIR / "run_discovery.py"),
                "--profile",
                str(tmp_profile),
                "--out",
                str(tmp_csv),
            ]
            if dry_run:
                cmd.append("--dry-run")

            proc = subprocess.run(
                cmd,
                cwd=str(ENGINE_DIR),
                capture_output=True,
                text=True,
                timeout=300,
                check=False,
            )
            if proc.returncode != 0:
                self._send_json(
                    500,
                    {
                        "ok": False,
                        "error": proc.stderr or "run_discovery.py failed",
                        "stdout": proc.stdout,
                        "stderr": proc.stderr,
                    },
                )
                return

            combined = f"{proc.stderr}\n{proc.stdout}"
            quota_match = re.search(r"total=(\d+)/", combined)
            quota_used = int(quota_match.group(1)) if quota_match else 0

            csv_rows: list[dict[str, str]] = []
            if not dry_run and tmp_csv.exists():
                with tmp_csv.open("r", encoding="utf-8", newline="") as fp:
                    csv_rows = list(csv.DictReader(fp))

            synced = _sync_to_supabase(
                csv_rows,
                run_id=run_id,
                niche_id=str(profile.get("niche_id") or "custom"),
                display_name=str(profile.get("display_name") or "Custom Niche"),
                city=str((profile.get("location") or {}).get("city") or ""),
                mode="dry_run" if dry_run else "live",
                platforms=profile.get("platforms") or {},
                keywords=profile.get("keywords") or [],
                quota_used=quota_used,
            )

            self._send_json(
                200,
                {
                    "ok": True,
                    "run_id": run_id,
                    "dryRun": dry_run,
                    "leads_found": len(csv_rows),
                    "synced_to_supabase": synced,
                    "quota_used": quota_used,
                    "stdout": proc.stdout,
                    "stderr": proc.stderr,
                },
            )
        except subprocess.TimeoutExpired:
            self._send_json(504, {"ok": False, "error": "Scrape timed out after 300s"})
        finally:
            for p in (tmp_profile, tmp_csv):
                if p and p.exists():
                    p.unlink(missing_ok=True)


def main() -> None:
    host = os.getenv("WORKER_HOST", "0.0.0.0")
    port = int(os.getenv("WORKER_PORT", "8000"))
    server = ThreadingHTTPServer((host, port), WorkerHandler)
    print(f"lead-forge-engine worker listening on http://{host}:{port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
