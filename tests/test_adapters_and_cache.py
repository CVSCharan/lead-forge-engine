import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from adapters import parse_apify_instagram_items, parse_google_maps_results, parse_serpapi_results
from query_cache import make_cache_key
from run_discovery import extract, is_excluded


def test_make_cache_key_is_deterministic_and_case_insensitive():
    k1 = make_cache_key("google_search", "  Live Band Hyderabad ")
    k2 = make_cache_key("google_search", "live band hyderabad")
    assert k1 == k2
    assert k1.startswith("google_search:")


def test_parse_serpapi_results_extracts_instagram_handle_and_filters_excluded():
    profile = {"exclude_keywords": ["karaoke"], "keywords": ["live band hyderabad"]}
    organic = [
        {
            "title": "The Acoustic Tribe (@acoustictribe.hyd) • Instagram photos and videos",
            "link": "https://www.instagram.com/acoustictribe.hyd/",
            "snippet": "Bookings: booking@acoustictribe.in | WhatsApp +91 98765 43210 | linktr.ee/acoustictribe",
        },
        {
            "title": "Hyderabad Karaoke Night • Instagram",
            "link": "https://www.instagram.com/hydkaraoke/",
            "snippet": "Weekly karaoke nights",
        },
        {
            "title": "Reel post",
            "link": "https://www.instagram.com/reel/XYZ123/",
            "snippet": "Live music reel",
        },
    ]

    leads = parse_serpapi_results(organic, profile, extract, is_excluded)
    assert "acoustictribe.hyd" in leads
    lead = leads["acoustictribe.hyd"]
    assert lead["band_name"] == "The Acoustic Tribe"
    assert lead["email"] == "booking@acoustictribe.in"
    assert lead["email_type"] == "custom_domain"
    assert lead["source"] == "google_search"
    assert "hydkaraoke" not in leads


def test_parse_apify_instagram_items_extracts_handles_and_links():
    profile = {"exclude_keywords": ["dj"], "keywords": ["live band"]}
    items = [
        {
            "ownerUsername": "deccanbeats",
            "ownerFullName": "Deccan Beats",
            "caption": "Live bookings: hello@deccanbeats.com",
            "externalUrl": "https://linktr.ee/deccanbeats",
        },
        {
            "ownerUsername": "djnight",
            "ownerFullName": "DJ Night",
            "caption": "Club DJ",
        },
    ]
    leads = parse_apify_instagram_items(items, profile, extract, is_excluded)
    assert "deccanbeats" in leads
    assert leads["deccanbeats"]["source"] == "instagram"
    assert leads["deccanbeats"]["email"] == "hello@deccanbeats.com"
    assert "djnight" not in leads


def test_parse_google_maps_results_extracts_phone_and_website():
    profile = {"exclude_keywords": [], "keywords": ["music venue"]}
    results = [
        {
            "title": "Moonshine Project",
            "type": "Live music venue",
            "address": "Jubilee Hills, Hyderabad",
            "phone": "+91 98490 12345",
            "website": "https://moonshineproject.in",
        }
    ]
    leads = parse_google_maps_results(results, profile, extract, is_excluded)
    assert "moonshine project" in leads
    lead = leads["moonshine project"]
    assert lead["source"] == "google_maps"
    assert lead["whatsapp"] == "+919849012345"
    assert "https://moonshineproject.in" in lead["external_links"]
