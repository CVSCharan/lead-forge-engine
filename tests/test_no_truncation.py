import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from adapters import parse_serpapi_results
from run_discovery import extract, is_excluded

LONG_NAME = "The Deccan Echo Collective Live Acoustic Ensemble " * 4
LONG_SNIPPET = "Bookings and press: " + ("live sets across Hyderabad venues, " * 40) + "contact booking@deccanecho.in"


def test_serpapi_lead_keeps_full_name_and_snippet():
    profile = {"exclude_keywords": [], "keywords": ["live band hyderabad"]}
    organic = [
        {
            "title": LONG_NAME.strip(),
            "link": "https://www.instagram.com/deccanecho/",
            "snippet": LONG_SNIPPET,
        }
    ]

    leads = parse_serpapi_results(organic, profile, extract, is_excluded)
    lead = next(iter(leads.values()))

    assert len(LONG_NAME.strip()) > 120
    assert len(LONG_SNIPPET) > 500
    assert lead["band_name"] == LONG_NAME.strip()
    assert lead["_bio_text"] == LONG_SNIPPET
    assert lead["_text"].endswith(LONG_SNIPPET + " https://www.instagram.com/deccanecho/")
