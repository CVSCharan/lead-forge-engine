import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from crawler import classify_email, pick_website_url
from run_discovery import extract, is_excluded, score


def test_classify_email():
    assert classify_email("band@gmail.com") == "personal"
    assert classify_email("booking@talentagency.in") == "agency"
    assert classify_email("hello@deccanecho.in") == "custom_domain"
    assert classify_email(None) == ""


def test_pick_website_url():
    custom, bio = pick_website_url(
        [
            "https://instagram.com/deccanecho",
            "https://linktr.ee/deccanecho",
            "https://deccanecho.in/bookings",
        ]
    )
    assert custom == "https://deccanecho.in/bookings"
    assert bio == "https://linktr.ee/deccanecho"


def test_extract_contacts():
    info = extract(
        "Book us at hello@band.in or https://wa.me/919876543210 https://instagram.com/deccanecho https://linktr.ee/deccan"
    )
    assert info["email"] == "hello@band.in"
    assert info["ig_handle"] == "deccanecho"
    assert info["whatsapp"] == "919876543210"
    assert info["has_link_in_bio"] is True


def test_is_excluded():
    profile = {"exclude_keywords": ["school", "news", "podcast"]}
    assert is_excluded(profile, "Indus International School", "Annual day") is True
    assert is_excluded(profile, "The Seher Band", "Live indie music in Hyderabad") is False


def test_score_rubric():
    profile = {
        "qualification_rubric": {
            "active_within_days": 60,
            "reach_band": {"min": 1000, "max": 100000},
            "weights": {"reachability": 35, "activity": 20, "website_gap": 15, "reach_band": 15, "budget_signal": 15},
        },
        "budget_signal_rules": [
            {"signal": "wedding_corporate", "points": 10, "detect": "regex", "pattern": "(wedding|corporate)"},
        ],
    }
    lead = {
        "email": "bookings@band.in",
        "whatsapp": None,
        "ig_handle": "band",
        "yt_subs": 15000,
        "last_upload_days": 10,
        "website_status": "none",
        "_text": "Available for wedding & corporate gigs",
        "external_links": [],
    }
    total, fired = score(profile, lead)
    assert total == 95
    assert fired == ["wedding_corporate"]
