import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from supabase_sync import _parse_signals, normalize_run_uuid, slugify


def test_slugify_normalizes_band_names():
    assert slugify("The Seher Band — Live!") == "the-seher-band-live"
    assert slugify("   ") == "lead"


def test_parse_signals_handles_pipe_and_json():
    assert _parse_signals("reach_band|no_custom_website|recent_activity") == [
        "reach_band",
        "no_custom_website",
        "recent_activity",
    ]
    assert _parse_signals('["a", "b"]') == ["a", "b"]
    assert _parse_signals("") == []


def test_normalize_run_uuid_handles_short_run_id():
    valid = str(uuid.uuid4())
    assert normalize_run_uuid(valid) == valid
    generated = normalize_run_uuid("a1b2c3d4")
    assert str(uuid.UUID(generated)) == generated
