"""Responsive images and social sharing cards.

Originals in images/ stay untouched and are not published. Each image used by the
site is resized into several WebP widths, so phones download a small file and
large screens a sharp one. Results are cached in .cache/images between builds.
"""

from __future__ import annotations

import hashlib
import io
import shutil
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

from markupsafe import Markup
from PIL import Image, ImageCms, ImageDraw, ImageFont, ImageOps

from utils import PUBLIC_DIR, ROOT, slugify

WIDTHS = (400, 640, 960, 1280, 1920)
QUALITY = 82
CACHE_DIR = ROOT / ".cache" / "images"

CARD_SIZE = (1200, 630)
CARD_BG = "#f4efe8"
CARD_INK = "#1a1917"
CARD_MUTED = "#6b6560"


def open_image(path: Path) -> Image.Image:
    """Open an image upright, in sRGB, without transparency."""
    image = ImageOps.exif_transpose(Image.open(path))
    profile = image.info.get("icc_profile")
    if profile and image.mode == "RGB":
        try:
            image = ImageCms.profileToProfile(
                image, ImageCms.ImageCmsProfile(io.BytesIO(profile)), ImageCms.createProfile("sRGB")
            )
        except ImageCms.PyCMSError:
            pass
    if image.mode in ("RGBA", "LA", "P"):
        image = image.convert("RGBA")
        backdrop = Image.new("RGBA", image.size, "white")
        image = Image.alpha_composite(backdrop, image)
    return image.convert("RGB")


@lru_cache(maxsize=None)
def variants(rel_path: str) -> dict:
    """Create the resized files for one image and describe them."""
    source = ROOT / rel_path
    digest = hashlib.sha256(source.read_bytes() + f"{WIDTHS}{QUALITY}".encode()).hexdigest()[:8]
    name = f"{slugify(source.stem)}-{digest}"

    image = open_image(source)
    width, height = image.size
    widths = [w for w in WIDTHS if w < width] + ([width] if width <= WIDTHS[-1] else [])

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    out_dir = PUBLIC_DIR / "images"
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for w in widths or [width]:
        filename = f"{name}-{w}.webp"
        cached = CACHE_DIR / filename
        if not cached.exists():
            resized = image.resize((w, round(height * w / width)), Image.LANCZOS) if w != width else image
            resized.save(cached, "WEBP", quality=QUALITY, method=5)
        shutil.copy(cached, out_dir / filename)
        files.append((w, f"images/{filename}"))

    r, g, b = image.resize((1, 1), Image.BOX).getpixel((0, 0))
    return {"width": width, "height": height, "files": files, "colour": f"#{r:02x}{g:02x}{b:02x}"}


def prepare(rel_paths: set[str]) -> None:
    """Resize all images up front, a few at a time (4 keeps memory use modest)."""
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(variants, sorted(rel_paths)))


def aspect_ratio(rel_path: str) -> float:
    """Width / height for the gallery, limited so extreme photos do not break a row."""
    info = variants(rel_path)
    return round(min(max(info["width"] / info["height"], 0.66), 1.5), 3)


def largest(rel_path: str) -> str:
    return variants(rel_path)["files"][-1][1]


def img_tag(rel_path: str, alt: str, root: str = "", sizes: str = "100vw", eager: bool = False, lazy: bool = True) -> Markup:
    """An <img> with srcset, intrinsic size (no layout shift) and a colour placeholder."""
    info = variants(rel_path)
    fallback = next((f for w, f in info["files"] if w >= 960), info["files"][-1][1])
    attrs = {
        "src": root + fallback,
        "srcset": ", ".join(f"{root}{f} {w}w" for w, f in info["files"]),
        "sizes": sizes,
        "width": info["width"],
        "height": info["height"],
        "alt": alt,
        "decoding": "async",
        "style": f"background-color:{info['colour']}",
    }
    if eager:
        attrs["fetchpriority"] = "high"
    elif lazy:
        attrs["loading"] = "lazy"
    return Markup("<img {}>").format(Markup(" ").join(Markup('{}="{}"').format(k, v) for k, v in attrs.items()))


def print_src(rel_path: str) -> str:
    """A JPEG large enough to print, so PDFs do not embed multi-megabyte originals."""
    source = ROOT / rel_path
    digest = hashlib.sha256(source.read_bytes()).hexdigest()[:12]
    cached = CACHE_DIR / f"print-{digest}.jpg"
    if not cached.exists():
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        image = open_image(source)
        image.thumbnail((2000, 2000), Image.LANCZOS)
        image.save(cached, "JPEG", quality=88, optimize=True)
    return cached.as_uri()


# ---------- Social sharing cards ----------

FONT_DIRS = (ROOT / "static" / "fonts", Path("/usr/share/fonts"), Path("/usr/local/share/fonts"), Path("C:/Windows/Fonts"))
SERIF_FONTS = (
    "CormorantGaramond-Regular*", "EBGaramond12-Regular*", "EBGaramond*Regular*", "GARA.TTF",
    "NotoSerifDisplay-Regular*", "NotoSerif-Regular*", "DejaVuSerif.ttf", "georgia.ttf",
)
SANS_FONTS = ("Inter-Regular*", "NotoSans-Regular*", "segoeui.ttf", "DejaVuSans.ttf", "arial.ttf")


@lru_cache(maxsize=None)
def _font_path(patterns: tuple[str, ...]) -> str | None:
    for pattern in patterns:
        for directory in FONT_DIRS:
            match = next(iter(sorted(directory.rglob(pattern))), None) if directory.exists() else None
            if match:
                return str(match)
    return None


def _font(patterns: tuple[str, ...], size: int):
    path = _font_path(patterns)
    return ImageFont.truetype(path, size) if path else ImageFont.load_default(size)


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> list[str]:
    lines: list[str] = []
    for word in text.split():
        trial = f"{lines[-1]} {word}" if lines else word
        if lines and draw.textlength(trial, font=font) <= max_width:
            lines[-1] = trial
        else:
            lines.append(word)
    return lines


def social_card(name: str, title: str, subtitle: str, signature: str, image_path: str | None, fill: bool = False) -> str:
    """Draw a 1200x630 card: text on the left, artwork on the right.

    Artworks are shown whole. With fill=True (portraits) the image fills the right side.
    """
    width, height = CARD_SIZE
    card = Image.new("RGB", CARD_SIZE, CARD_BG)
    draw = ImageDraw.Draw(card)
    margin, text_width = 72, 500

    if image_path:
        image = Image.open(CACHE_DIR / Path(largest(image_path)).name).convert("RGB")
        if fill:
            image = ImageOps.fit(image, (520, height), Image.LANCZOS, centering=(0.5, 0.2))
            card.paste(image, (width - 520, 0))
        else:
            image = ImageOps.contain(image, (540, 518), Image.LANCZOS)
            x, y = width - 56 - 540 + (540 - image.width) // 2, (height - image.height) // 2
            draw.rectangle((x - 1, y - 1, x + image.width, y + image.height), outline="#d9d3cb")
            card.paste(image, (x, y))
    else:
        text_width = width - 2 * margin

    for size in range(76, 35, -4):
        title_font = _font(SERIF_FONTS, size)
        lines = _wrap(draw, title, title_font, text_width)
        if len(lines) <= 4 and all(draw.textlength(line, font=title_font) <= text_width for line in lines):
            break
    line_height = round(size * 1.08)
    sub_font = _font(SANS_FONTS, 25)
    sub_lines = _wrap(draw, subtitle, sub_font, text_width)[:3]

    y = (height - len(lines) * line_height - 28 - len(sub_lines) * 36) // 2 - 16
    draw.line((margin, y - 28, margin + 48, y - 28), fill=CARD_INK, width=2)
    for line in lines:
        draw.text((margin, y), line, font=title_font, fill=CARD_INK)
        y += line_height
    y += 28
    for line in sub_lines:
        draw.text((margin, y), line, font=sub_font, fill=CARD_MUTED)
        y += 36
    draw.text((margin, height - 76), signature, font=_font(SANS_FONTS, 22), fill=CARD_INK)

    buffer = io.BytesIO()
    card.save(buffer, "JPEG", quality=88, optimize=True, progressive=True)
    data = buffer.getvalue()
    # The hash makes social networks fetch a fresh card after an edit.
    rel = f"social/{name}-{hashlib.sha256(data).hexdigest()[:8]}.jpg"
    out = PUBLIC_DIR / rel
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    return rel
