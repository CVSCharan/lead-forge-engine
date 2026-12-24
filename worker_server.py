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

from dotenv import load_dotenv

from supabase_sync import claim_run, finalize_run_failure, sync_to_supabase

load_dotenv(Path(__file__).resolve().parent / ".env")

ENGINE_DIR = Path(__file__).resolve().parent
MAX_BODY_BYTES = 1_048_576


class WorkerHandler(BaseHTTPRequestHandler):
    """Handles /health and authenticated /scrape requests."""

    def _send_json(self, status: int, body: dict[str, Any]) -> None:
        raw = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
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
        if not secret:
            self._send_json(503, {"ok": False, "error": "Worker authentication is not configured"})
            return

        auth = self.headers.get("Authorization", "")
        if not hmac.compare_digest(auth, f"Bearer {secret}"):
            self._send_json(401, {"ok": False, "error": "Unauthorized"})
            return

        try:
            length = int(self.headers.get("Content-Length") or "0")
            if length <= 0 or length > MAX_BODY_BYTES:
                self._send_json(413, {"ok": False, "error": "Request body must be between 1 byte and 1 MiB"})
                return
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, json.JSONDecodeError, UnicodeDecodeError):
            self._send_json(400, {"ok": False, "error": "Invalid JSON body"})
            return

        if not isinstance(payload, dict):
            self._send_json(400, {"ok": False, "error": "JSON body must be an object"})
            return
        profile = payload.get("profile")
        if not isinstance(profile, dict):
            self._send_json(400, {"ok": False, "error": "Missing profile object"})
            return

        run_id = str(payload.get("run_id") or uuid.uuid4())
        dry_run = bool(payload.get("dryRun", False))

        mode = "dry_run" if dry_run else "live"
        niche_id = str(profile.get("niche_id") or "custom")
        display_name = str(profile.get("display_name") or "Custom Niche")
        city = str((profile.get("location") or {}).get("city") or "")

        if not dry_run:
            claim_state, _ = claim_run(
                run_id,
                niche_id=niche_id,
                display_name=display_name,
                city=city,
                mode=mode,
            )
            if claim_state == "in_flight":
                self._send_json(
                    409,
                    {"ok": False, "error": "Run already in flight", "run_id": run_id, "run_status": "running"},
                )
                return
            if claim_state == "completed":
                self._send_json(
                    409,
                    {"ok": False, "error": "Run already completed", "run_id": run_id, "run_status": "completed"},
                )
                return
            if claim_state == "error":
                self._send_json(503, {"ok": False, "error": "Could not reserve run slot"})
                return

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
                if not dry_run:
                    finalize_run_failure(run_id)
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

            synced = sync_to_supabase(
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
            if not dry_run:
                finalize_run_failure(run_id)
            self._send_json(504, {"ok": False, "error": "Scrape timed out after 300s"})
        except Exception as exc:  # noqa: BLE001
            if not dry_run:
                finalize_run_failure(run_id)
            self._send_json(500, {"ok": False, "error": str(exc) or "Scrape failed"})
        finally:
            for path in (tmp_profile, tmp_csv):
                if path and path.exists():
                    path.unlink(missing_ok=True)


def main() -> None:
    host = os.getenv("WORKER_HOST", "0.0.0.0")
    port = int(os.getenv("WORKER_PORT", "8000"))
    server = ThreadingHTTPServer((host, port), WorkerHandler)
    print(f"lead-forge-engine worker listening on http://{host}:{port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
