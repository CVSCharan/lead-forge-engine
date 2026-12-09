"""Universal Link-in-Bio harvester and custom website auditor (zero extra deps)."""
import re
from urllib.parse import urlparse
import httpx

SOCIAL_HOSTS = (
    "youtube.com",
    "youtu.be",
    "instagram.com",
    "facebook.com",
    "fb.com",
    "twitter.com",
    "x.com",
    "open.spotify.com",
    "spotify.com",
    "music.apple.com",
    "soundcloud.com",
    "bandcamp.com",
    "wa.me",
    "whatsapp.com",
    "t.me",
    "bit.ly",
    "goo.gl",
)
BIO_HOSTS = ("linktr.ee", "beacons.ai", "bio.link", "linkin.bio", "taplink.cc")
BOOKING_RE = re.compile(r"(book|booking|contact|inquir|whatsapp|wa\.me|mailto:|<form)", re.I)
TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)
VIEWPORT_RE = re.compile(r'<meta[^>]+name=["\']viewport["\']', re.I)
HREF_RE = re.compile(r'href=["\'](https?://[^"\']+)["\']', re.I)


def classify_email(email: str | None) -> str:
    if not email or "@" not in email:
        return ""
    domain = email.split("@", 1)[1].lower()
    if domain in ("gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "icloud.com"):
        return "personal"
    if any(k in domain for k in ("manage", "agency", "entertainment", "talent", "events")):
        return "agency"
    return "custom_domain"


def pick_website_url(links: list[str]) -> tuple[str | None, str | None]:
    """Return (custom_website_url, link_in_bio_url)."""
    bio_url = None
    custom_url = None
    for raw in links:
        try:
            host = urlparse(raw).netloc.lower().lstrip("www.")
        except Exception:
            continue
        if not host:
            continue
        if any(b in host for b in BIO_HOSTS):
            bio_url = bio_url or raw
        elif not any(s in host for s in SOCIAL_HOSTS):
            custom_url = custom_url or raw
    return custom_url, bio_url


def crawl_bio_links(client: httpx.Client, bio_url: str) -> list[str]:
    """Fetch a Link-in-Bio page and return discovered outbound URLs."""
    try:
        r = client.get(bio_url, follow_redirects=True, timeout=8)
        if r.status_code >= 400:
            return []
        return list(dict.fromkeys(HREF_RE.findall(r.text)))[:20]
    except Exception:
        return []


def audit_website(client: httpx.Client, url: str) -> dict:
    """Lightweight audit to determine if an existing website needs an upgrade."""
    issues: list[str] = []
    if not url.lower().startswith("https://"):
        issues.append("no_https")
    try:
        r = client.get(url, follow_redirects=True, timeout=8)
        html = r.text[:150_000]
        if r.status_code >= 400:
            issues.append(f"http_{r.status_code}")
        if not VIEWPORT_RE.search(html):
            issues.append("not_mobile_friendly")
        if not BOOKING_RE.search(html):
            issues.append("no_booking_or_contact_cta")
        title_m = TITLE_RE.search(html)
        title = re.sub(r"\s+", " ", title_m.group(1)).strip()[:120] if title_m else ""
        return {
            "reachable": r.status_code < 400,
            "status_code": r.status_code,
            "title": title,
            "issues": issues,
        }
    except Exception:
        return {"reachable": False, "status_code": 0, "title": "", "issues": ["unreachable"]}
