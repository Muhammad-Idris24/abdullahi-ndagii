"""Structured data (schema.org) and other search-engine helpers."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from utils import ROOT


def normalise_base_url(url: str | None) -> str:
    """Lowercase the host and drop the trailing slash so every page has one address."""
    parts = urlsplit((url or "").strip().rstrip("/"))
    return urlunsplit((parts.scheme, parts.netloc.lower(), parts.path, "", ""))


def shorten(text: str, limit: int = 158) -> str:
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rsplit(" ", 1)[0].rstrip(" ,.;:—-") + "…"


def identity(site: dict[str, Any], artist: dict[str, Any]) -> list[dict[str, Any]]:
    """The artist and the website, included on every page."""
    base = site["base_url"]
    person = {
        "@type": "Person",
        "@id": f"{base}/#artist",
        "name": artist["full_name"],
        "alternateName": ["Abdullahi Ndagii", "Abdullahi Ndagi"],
        "jobTitle": artist["professional_title"],
        "description": shorten(artist["biography"], 400),
        "url": f"{base}/about.html",
        "homeLocation": {"@type": "Place", "name": artist["location"]},
        "sameAs": [s["url"] for s in artist.get("social_links") or [] if s.get("url")],
    }
    if artist.get("portrait"):
        import images
        person["image"] = f"{base}/{images.largest(artist['portrait'])}"
    website = {
        "@type": "WebSite",
        "@id": f"{base}/#website",
        "name": site["site_title"],
        "url": f"{base}/",
        "description": site["site_description"],
        "inLanguage": site.get("language", "en"),
        "publisher": {"@id": f"{base}/#artist"},
    }
    return [person, website]


def breadcrumbs(base: str, trail: list[tuple[str, str]]) -> dict[str, Any]:
    return {
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": i, "name": name, "item": f"{base}/{path}"}
            for i, (name, path) in enumerate(trail, 1)
        ],
    }


def collection(base: str, path: str, name: str, items: list[tuple[str, str]]) -> dict[str, Any]:
    return {
        "@type": "CollectionPage",
        "name": name,
        "url": f"{base}/{path}",
        "author": {"@id": f"{base}/#artist"},
        "mainEntity": {
            "@type": "ItemList",
            "itemListElement": [
                {"@type": "ListItem", "position": i, "name": title, "url": f"{base}/{url}"}
                for i, (title, url) in enumerate(items, 1)
            ],
        },
    }


def artwork(base: str, path: str, art: dict[str, Any], image_url: str) -> dict[str, Any]:
    data: dict[str, Any] = {
        "@type": "VisualArtwork",
        "name": art["title"],
        "url": f"{base}/{path}",
        "image": image_url,
        "creator": {"@id": f"{base}/#artist"},
        "copyrightHolder": {"@id": f"{base}/#artist"},
        "dateCreated": str(art["year"]),
        "artMedium": art["medium"],
        "size": art["dimensions"],
    }
    if art.get("description"):
        data["description"] = art["description"]
    if art.get("tags"):
        data["keywords"] = ", ".join(art["tags"])
    if art.get("series"):
        data["isPartOf"] = {"@type": "CreativeWorkSeries", "name": art["series"]}
    if art.get("price_usd") and art.get("availability") in ("available", "sold"):
        state = "InStock" if art["availability"] == "available" else "SoldOut"
        data["offers"] = {
            "@type": "Offer",
            "price": art["price_usd"],
            "priceCurrency": "USD",
            "availability": f"https://schema.org/{state}",
            "url": f"{base}/{path}",
        }
    return data


def last_modified(paths: list[Path]) -> str | None:
    """Date of the last commit touching these files, or None when git cannot say."""
    try:
        result = subprocess.run(
            ["git", "log", "-1", "--format=%cs", "--", *map(str, paths)],
            cwd=ROOT, capture_output=True, text=True, timeout=20, check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() or None
