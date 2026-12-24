import base64
import json
from pathlib import Path

sys_path = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0, str(sys_path))

import worker_server  # noqa: E402
from supabase_sync import claim_run, finalize_run_failure  # noqa: E402


def test_claim_run_states(monkeypatch):
    calls = []

    class Resp:
        def __init__(self, status, data=None):
            self.status_code = status
            self._data = data or []

        def json(self):
            return self._data

    class Client:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def post(self, url, headers=None, json=None):
            calls.append(("post", url, json))
            return Resp(201)

        def get(self, url, headers=None, params=None):
            return Resp(200, [{"status": "running"}])

        def patch(self, url, headers=None, json=None):
            return Resp(200, [{"id": "x"}])

    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "test-key")
    monkeypatch.setattr("supabase_sync.httpx.Client", Client)

    state, _ = claim_run("run-1", niche_id="n", display_name="N", city="C", mode="live")
    assert state == "claimed"
    assert calls[0][2]["status"] == "running"


def test_claim_run_detects_in_flight(monkeypatch):
    class Resp:
        def __init__(self, status, data=None):
            self.status_code = status
            self._data = data or []

        def json(self):
            return self._data

    class Client:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def post(self, url, headers=None, json=None):
            return Resp(409)

        def get(self, url, headers=None, params=None):
            return Resp(200, [{"status": "running"}])

        def patch(self, url, headers=None, json=None):
            return Resp(200, [])

    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "test-key")
    monkeypatch.setattr("supabase_sync.httpx.Client", Client)

    state, _ = claim_run("run-1", niche_id="n", display_name="N", city="C", mode="live")
    assert state == "in_flight"


def test_finalize_failure_marks_failed(monkeypatch):
    seen = {}

    class Resp:
        status_code = 204

    class Client:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def patch(self, url, headers=None, json=None):
            seen["url"] = url
            seen["json"] = json
            return Resp()

    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "test-key")
    monkeypatch.setattr("supabase_sync.httpx.Client", Client)

    finalize_run_failure("run-1")
    assert seen["json"] == {"status": "failed"}
