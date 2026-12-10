import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from supabase_sync import _parse_signals, slugify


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
