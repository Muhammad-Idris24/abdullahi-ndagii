"""Main build script for the Abdullahi Ndagi Adamu artist portfolio.

Pipeline:
1. Validate content (fail on errors).
2. Ensure clean public/ output folder.
3. Copy static assets (css, js, icons, admin redirect, favicon).
4. Load content files (artist, artworks, projects, exhibitions, cv, settings).
5. Render every page using Jinja2 templates.
6. Resize images, draw sharing cards, generate sitemap.xml and robots.txt.
7. Generate PDFs (portfolio, cv, each project).

Output directory: public/
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from jinja2 import Environment, FileSystemLoader, select_autoescape

import images
import seo
from utils import (
    CONTENT_DIR,
    PUBLIC_DIR,
    ROOT,
    TEMPLATES_DIR,
    copy_static_assets,
    ensure_public_dir,
    load_all_json,
    load_json,
    paragraphs,
    write_text,
)

from validate import validate_all


# ---------- Jinja environment ----------

def jinja_env() -> Environment:
    env = Environment(
        loader=FileSystemLoader([str(TEMPLATES_DIR), str(ROOT)]),
        autoescape=select_autoescape(enabled_extensions=("html", "xml")),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["nl2br"] = _nl2br
    env.filters["date_display"] = _date_display
    env.filters["paragraphs"] = paragraphs
    env.globals["img"] = images.img_tag
    env.globals["ratio"] = images.aspect_ratio
    return env


def _nl2br(value: str) -> str:
    import markupsafe
    if not value:
        return ""
    escaped = markupsafe.escape(value)
    return markupsafe.Markup("<br>\n").join(escaped.splitlines())


def _date_display(value: str) -> str:
    if not value:
        return ""
    try:
        dt = datetime.fromisoformat(value)
        return dt.strftime("%B %Y")
    except ValueError:
        return value


# ---------- Content loading ----------

def load_site_context() -> dict[str, Any]:
    site = load_json(CONTENT_DIR / "settings" / "site.json")
    site["base_url"] = seo.normalise_base_url(site.get("base_url"))
    artist = load_json(CONTENT_DIR / "artist" / "profile.json")

    artworks_all = load_all_json(CONTENT_DIR / "artworks")
    artworks = sorted(
        [a for a in artworks_all if a.get("published", True)],
        key=lambda a: (a.get("order", 999), a.get("year", 0)),
        reverse=False,
    )
    featured_artworks = [a for a in artworks if a.get("featured", False)]

    projects_all = load_all_json(CONTENT_DIR / "projects")
    projects = sorted(
        [p for p in projects_all if p.get("published", True)],
        key=lambda p: (p.get("order", 999),),
    )

    exhibitions = sorted(
        [e for e in load_all_json(CONTENT_DIR / "exhibitions") if e.get("published", True)],
        key=lambda e: (e.get("order", 999), -int(e.get("year", 0))),
    )

    cv = load_json(CONTENT_DIR / "cv" / "cv.json")

    artwork_by_slug = {a["slug"]: a for a in artworks}
    project_by_slug = {p["slug"]: p for p in projects}

    for proj in projects:
        proj["artworks_objects"] = [
            artwork_by_slug[s] for s in proj.get("artworks", []) if s in artwork_by_slug
        ]

    for art in artworks:
        project_slug = art.get("project") or art.get("series_project")
        if project_slug and project_slug in project_by_slug:
            art["project_object"] = project_by_slug[project_slug]

    return {
        "site": site,
        "artist": artist,
        "artworks": artworks,
        "featured_artworks": featured_artworks,
        "projects": projects,
        "exhibitions": exhibitions,
        "cv": cv,
        "artwork_by_slug": artwork_by_slug,
        "project_by_slug": project_by_slug,
        "current_year": datetime.now(tz=UTC).year,
        "build_time": datetime.now(tz=UTC).isoformat(),
    }


# ---------- Rendering ----------

def render_page(env: Environment, template_name: str, filename: str, page_ctx: dict[str, Any]) -> None:
    template = env.get_template(template_name)
    html = template.render(**page_ctx)
    write_text(PUBLIC_DIR / filename, html)


def render_all_pages(ctx: dict[str, Any]) -> None:
    env = jinja_env()
    site, artist = ctx["site"], ctx["artist"]
    base = site["base_url"]
    name = artist["full_name"]
    artworks, projects = ctx["artworks"], ctx["projects"]
    default_image = site.get("default_share_image") or artist.get("portrait")
    images.prepare({
        path for path in (
            artist.get("portrait"),
            default_image,
            *(a["image"] for a in artworks),
            *(p.get("featured_image") for p in projects),
            *(i["src"] if isinstance(i, dict) else i for p in projects for i in p.get("project_images") or []),
        ) if path
    })
    asset_version = hashlib.sha256(
        (ROOT / "static/css/styles.css").read_bytes() + (ROOT / "static/js/main.js").read_bytes()
    ).hexdigest()[:8]

    def _page(
        template: str,
        filename: str,
        title: str,
        description: str,
        *,
        card: tuple[str, str],
        image: str | None = None,
        fill: bool = False,
        schema: list[dict[str, Any]] | None = None,
        trail: list[tuple[str, str]] | None = None,
        **extra: Any,
    ) -> None:
        """Render one page with its canonical URL, sharing card and structured data."""
        path = "" if filename == "index.html" else filename
        card_name = filename.removesuffix(".html").replace("/", "-")
        share_image = images.social_card(card_name, *card, signature=name, image_path=image, fill=fill)
        graph = [*seo.identity(site, artist), *(schema or [])]
        if trail:
            graph.append(seo.breadcrumbs(base, [("Home", ""), *trail]))
        render_page(env, template, filename, {
            **ctx,
            "page_title": title,
            "page_description": seo.shorten(description),
            "page_url": f"{base}/{path}",
            "share_image_url": f"{base}/{share_image}",
            "share_image_alt": f"{card[0]} by {name}" if card[0] != name else f"{name}, {artist['professional_title']}",
            "root": "../" * filename.count("/"),
            "active": filename,
            "asset_version": asset_version,
            "schema": {"@context": "https://schema.org", "@graph": graph},
            **extra,
        })

    # Home
    featured_project = next((p for p in projects if p["slug"] == "what-we-carry"), projects[0] if projects else None)
    _page(
        "index.html", "index.html",
        site["site_title"], site["site_description"],
        card=(name, f"{artist['professional_title']} · {artist['location']}"),
        image=artist.get("portrait") or default_image, fill=bool(artist.get("portrait")),
        selected_works=(ctx["featured_artworks"] or artworks)[:6],
        featured_project=featured_project,
        selected_exhibitions=ctx["exhibitions"][:3],
    )

    # Work index and artwork pages
    _page(
        "work.html", "work.html",
        "Artworks by Abdullahi Ndagii | Nigerian Visual Artist",
        "Explore paintings by Abdullahi Ndagii (Abdullahi Ndagi Adamu), a Nigerian visual artist exploring memory, cultural identity, and Kupa heritage.",
        card=("Work", f"{len(artworks)} paintings and mixed-media works"),
        image=artworks[0]["image"] if artworks else default_image,
        schema=[seo.collection(base, "work.html", "Work", [(a["title"], f"work/{a['slug']}.html") for a in artworks])],
        trail=[("Work", "work.html")],
    )
    for i, art in enumerate(artworks):
        slug = art["slug"]
        filename = f"work/{slug}.html"
        series = (art.get("series") or "").strip()
        related = [a for a in artworks if series and a["slug"] != slug and (a.get("series") or "").strip() == series][:3]
        facts = f"{art['title']} ({art['year']}), {art['medium']}, {art['dimensions']}."
        _page(
            "artwork.html", filename,
            f"{art['title']} | Abdullahi Ndagii Artwork",
            f"{facts} {art.get('description') or 'A painting by Abdullahi Ndagii (Abdullahi Ndagi Adamu), Nigerian visual artist.'}",
            card=(art["title"], f"{art['medium']}, {art['year']}"),
            image=art["image"],
            schema=[seo.artwork(base, filename, art, f"{base}/{images.largest(art['image'])}")],
            trail=[("Work", "work.html"), (art["title"], filename)],
            page_type="article",
            artwork=art,
            prev_artwork=artworks[i - 1] if len(artworks) > 1 else None,
            next_artwork=artworks[(i + 1) % len(artworks)] if len(artworks) > 1 else None,
            related_works=related,
        )

    # Projects index and project pages
    _page(
        "projects.html", "projects.html",
        "Art Projects | Abdullahi Ndagii, Nigerian Visual Artist",
        "Explore art series and projects by Abdullahi Ndagii (Abdullahi Ndagi Adamu), including works about memory, place, and the River Niger.",
        card=("Projects", "Bodies of work and series"),
        image=next((p["featured_image"] for p in projects if p.get("featured_image")), default_image),
        schema=[seo.collection(base, "projects.html", "Projects", [(p["title"], f"projects/{p['slug']}.html") for p in projects])],
        trail=[("Projects", "projects.html")],
    )
    for proj in projects:
        filename = f"projects/{proj['slug']}.html"
        cover = proj.get("featured_image") or next((a["image"] for a in proj["artworks_objects"]), default_image)
        _page(
            "project.html", filename,
            f"{proj['title']} | Art Series by Abdullahi Ndagii",
            f"{proj['summary']} By Abdullahi Ndagii, Nigerian visual artist.",
            card=(proj["title"], proj.get("subtitle") or str(proj["year"])),
            image=cover,
            schema=[seo.collection(base, filename, proj["title"], [(a["title"], f"work/{a['slug']}.html") for a in proj["artworks_objects"]])],
            trail=[("Projects", "projects.html"), (proj["title"], filename)],
            project=proj,
        )

    portrait = {"image": artist.get("portrait") or default_image, "fill": bool(artist.get("portrait"))}
    _page(
        "about.html", "about.html",
        "About Abdullahi Ndagii | Nigerian Visual Artist",
        "Meet Abdullahi Ndagii (Abdullahi Ndagi Adamu), a Nigerian visual artist whose work explores abstraction, symbolism, memory, and human experience.",
        card=("About the artist", f"Biography and statement of {name}"), **portrait,
        schema=[{"@type": "ProfilePage", "url": f"{base}/about.html", "mainEntity": {"@id": f"{base}/#artist"}}],
        trail=[("About", "about.html")],
    )
    _page(
        "exhibitions.html", "exhibitions.html",
        "Exhibitions | Abdullahi Ndagii, Nigerian Artist",
        "Selected exhibitions, anthologies, and public presentations by Abdullahi Ndagii, Nigerian visual artist.",
        card=("Exhibitions", "Shows, anthologies and presentations"), image=default_image,
        trail=[("Exhibitions", "exhibitions.html")],
    )
    _page(
        "cv.html", "cv.html",
        "Artist CV | Abdullahi Ndagii",
        "Education, workshops, publications, exhibitions, and professional experience of Abdullahi Ndagii (Abdullahi Ndagi Adamu), Nigerian visual artist.",
        card=("Curriculum Vitae", artist["professional_title"]), **portrait,
        trail=[("CV", "cv.html")],
    )
    _page(
        "contact.html", "contact.html",
        "Contact Abdullahi Ndagii | Art Enquiries",
        "Contact Abdullahi Ndagii (Abdullahi Ndagi Adamu) for artwork, commissions, exhibitions, collaborations, and press enquiries.",
        card=("Get in touch", "Commissions, exhibitions and press"), **portrait,
        trail=[("Contact", "contact.html")],
    )
    # GitHub Pages serves this for any missing address, at any depth, so links are absolute.
    _page(
        "404.html", "404.html",
        "Page not found | Abdullahi Ndagii", "This page could not be found.",
        card=("Page not found", name), image=default_image,
        root=f"{base}/", noindex=True,
    )

    print("  [OK] All HTML pages and sharing cards rendered.")


def generate_sitemap_and_robots(ctx: dict[str, Any]) -> None:
    base = ctx["site"]["base_url"]
    entries: list[tuple[str, list[Path], list[str]]] = [
        (page, [CONTENT_DIR / folder for folder in folders], [])
        for page, folders in {
            "": ["artist", "artworks", "projects", "exhibitions"],
            "work.html": ["artworks"],
            "projects.html": ["projects"],
            "about.html": ["artist"],
            "exhibitions.html": ["exhibitions"],
            "cv.html": ["cv", "exhibitions"],
            "contact.html": ["artist"],
        }.items()
    ]
    entries += [(f"work/{a['slug']}.html", [CONTENT_DIR / "artworks" / f"{a['slug']}.json"], [a["image"]]) for a in ctx["artworks"]]
    entries += [
        (f"projects/{p['slug']}.html", [CONTENT_DIR / "projects" / f"{p['slug']}.json"],
         [p["featured_image"]] if p.get("featured_image") else [])
        for p in ctx["projects"]
    ]

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">',
    ]
    for path, sources, pictures in entries:
        modified = seo.last_modified(sources)
        lines.append(f"  <url><loc>{escape(f'{base}/{path}')}</loc>" + (f"<lastmod>{modified}</lastmod>" if modified else ""))
        lines += [f"    <image:image><image:loc>{escape(f'{base}/{images.largest(i)}')}</image:loc></image:image>" for i in pictures]
        lines.append("  </url>")
    lines.append("</urlset>")
    write_text(PUBLIC_DIR / "sitemap.xml", "\n".join(lines) + "\n")
    write_text(PUBLIC_DIR / "robots.txt", f"User-agent: *\nAllow: /\n\nSitemap: {base}/sitemap.xml\n")
    write_text(PUBLIC_DIR / "site.webmanifest", json.dumps({
        "name": ctx["artist"]["full_name"],
        "short_name": ctx["artist"]["full_name"].split()[0],
        "start_url": "./",
        "display": "browser",
        "background_color": "#faf8f5",
        "theme_color": "#faf8f5",
        "icons": [{"src": f"static/icons/icon-{s}.png", "sizes": f"{s}x{s}", "type": "image/png"} for s in (192, 512)],
    }, indent=2))
    print("  [OK] sitemap.xml, robots.txt and web manifest generated.")


# ---------- Main ----------

def main() -> int:
    print(f"Abdullahi Ndagi Adamu — Portfolio Build\nBuild timestamp: {datetime.now(tz=UTC).isoformat()}")
    print("-" * 60)

    errors = validate_all()
    if errors:
        print(f"\nBUILD FAILED: {len(errors)} content validation error(s):")
        for e in errors:
            print(f"  - {e}")
        return 1
    print("  [OK] Content validation passed.")

    ensure_public_dir()
    copy_static_assets()
    print("  [OK] Static assets copied to public/.")

    ctx = load_site_context()
    render_all_pages(ctx)
    generate_sitemap_and_robots(ctx)

    # Import and run PDF generator
    try:
        import pdf_generator
        pdf_generator.generate_all()
    except Exception as pdf_err:
        print(f"  [WARN] PDF generation skipped: {pdf_err}")

    print("-" * 60)
    print(f"Build complete. Output: {PUBLIC_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
