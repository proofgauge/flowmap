"""Cross-platform font discovery for studio-grade typography."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PIL import ImageFont

_FONT_DIRS = [
    Path("/usr/share/fonts"),
    Path("/usr/local/share/fonts"),
    Path("/Library/Fonts"),
    Path("/System/Library/Fonts"),
    Path.home() / ".local/share/fonts",
    Path.home() / "Library/Fonts",
]

_STYLE_CANDIDATES: dict[str, dict[str, list[str]]] = {
    "editorial": {
        "title": [
            "IBMPlexSerif-Bold.ttf",
            "SourceSerifPro-Bold.ttf",
            "DejaVuSerif-Bold.ttf",
            "LiberationSerif-Bold.ttf",
        ],
        "subtitle": [
            "SourceSansPro-Regular.ttf",
            "IBMPlexSerif-Regular.ttf",
            "DejaVuSans.ttf",
        ],
        "label_bold": [
            "SourceSansPro-Bold.ttf",
            "SourceSansPro-Semibold.ttf",
            "DejaVuSans-Bold.ttf",
        ],
        "label_regular": [
            "SourceSansPro-Regular.ttf",
            "DejaVuSans.ttf",
        ],
        "mono": [
            "IBMPlexMono-Medium.ttf",
            "IBMPlexMono-Regular.ttf",
            "DejaVuSansMono.ttf",
        ],
    },
    "sans": {
        "title": [
            "SourceSansPro-Bold.ttf",
            "SourceSansPro-Black.ttf",
            "DejaVuSans-Bold.ttf",
        ],
        "subtitle": [
            "SourceSansPro-Regular.ttf",
            "DejaVuSans.ttf",
        ],
        "label_bold": [
            "SourceSansPro-Semibold.ttf",
            "SourceSansPro-Bold.ttf",
            "DejaVuSans-Bold.ttf",
        ],
        "label_regular": [
            "SourceSansPro-Regular.ttf",
            "DejaVuSans.ttf",
        ],
        "mono": [
            "IBMPlexMono-SemiBold.ttf",
            "IBMPlexMono-Regular.ttf",
            "DejaVuSansMono.ttf",
        ],
    },
    "economist": {
        "title": [
            "SourceSansPro-Black.ttf",
            "SourceSansPro-Bold.ttf",
            "DejaVuSans-Bold.ttf",
        ],
        "subtitle": [
            "SourceSansPro-Regular.ttf",
            "DejaVuSans.ttf",
        ],
        "label_bold": [
            "SourceSansPro-Bold.ttf",
            "SourceSansPro-Semibold.ttf",
            "DejaVuSans-Bold.ttf",
        ],
        "label_regular": [
            "SourceSansPro-Regular.ttf",
            "DejaVuSans.ttf",
        ],
        "mono": [
            "IBMPlexMono-Medium.ttf",
            "DejaVuSansMono.ttf",
        ],
    },
    "blueprint": {
        "title": [
            "IBMPlexMono-Bold.ttf",
            "DejaVuSansMono-Bold.ttf",
            "DejaVuSans-Bold.ttf",
        ],
        "subtitle": [
            "IBMPlexMono-Regular.ttf",
            "DejaVuSansMono.ttf",
        ],
        "label_bold": [
            "IBMPlexMono-SemiBold.ttf",
            "IBMPlexMono-Bold.ttf",
            "DejaVuSansMono-Bold.ttf",
        ],
        "label_regular": [
            "IBMPlexMono-Regular.ttf",
            "DejaVuSansMono.ttf",
        ],
        "mono": [
            "IBMPlexMono-Regular.ttf",
            "DejaVuSansMono.ttf",
        ],
    },
}


@lru_cache(maxsize=1)
def _index_font_files() -> dict[str, Path]:
    """Scan standard system font directories once and index by filename."""
    found: dict[str, Path] = {}
    for root in _FONT_DIRS:
        if not root.exists():
            continue
        for ext in ("*.ttf", "*.otf", "*.ttc"):
            for p in root.rglob(ext):
                if p.name not in found:
                    found[p.name] = p
    return found


@lru_cache(maxsize=128)
def load_font(style: str, role: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Resolve and load a crisp TrueType font for the given theme style and role."""
    size = max(8, int(round(size)))
    index = _index_font_files()
    style_map = _STYLE_CANDIDATES.get(style, _STYLE_CANDIDATES["sans"])
    candidates = style_map.get(role, style_map["label_regular"])

    for filename in candidates:
        path = index.get(filename)
        if path is not None:
            try:
                return ImageFont.truetype(str(path), size=size)
            except OSError:
                continue

    for fallback in ("DejaVuSans-Bold.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf"):
        path = index.get(fallback)
        if path is not None:
            try:
                return ImageFont.truetype(str(path), size=size)
            except OSError:
                continue

    return ImageFont.load_default()
