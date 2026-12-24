"""Studio-grade visual themes for flowmap."""

from __future__ import annotations

from dataclasses import dataclass

RGB = tuple[int, int, int]


def hex_to_rgb(hex_color: str) -> RGB:
    """Parse '#RRGGBB' or 'RRGGBB' into an RGB tuple."""
    h = hex_color.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        raise ValueError(f"Invalid hex color: {hex_color!r}")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


@dataclass(frozen=True, slots=True)
class Theme:
    """Complete color, typography, and surface specification for a visual theme."""

    name: str
    display_name: str
    description: str
    is_dark: bool
    bg_primary: RGB
    bg_secondary: RGB
    surface_pill: RGB
    surface_pill_alpha: int
    surface_pill_border: RGB
    text_primary: RGB
    text_secondary: RGB
    text_muted: RGB
    accent: RGB
    rule_color: RGB
    grid_color: RGB | None
    palette: tuple[RGB, ...]
    ribbon_alpha: float
    ribbon_focus_alpha: float
    ribbon_dim_alpha: float
    ribbon_edge_alpha: int
    node_border_alpha: int
    particle_glow: bool
    font_style: str  # "editorial" | "sans" | "economist" | "blueprint"
    top_accent_bar: bool = False
    paper_grain: float = 0.0
    blueprint_grid: bool = False
    vignette_strength: float = 0.0


THEMES: dict[str, Theme] = {
    "editorial-cream": Theme(
        name="editorial-cream",
        display_name="Editorial Cream",
        description="Warm documentary print aesthetic with archival paper grain and rich ink ribbons.",
        is_dark=False,
        bg_primary=(246, 241, 231),
        bg_secondary=(238, 231, 217),
        surface_pill=(248, 244, 236),
        surface_pill_alpha=225,
        surface_pill_border=(210, 198, 178),
        text_primary=(28, 25, 23),
        text_secondary=(78, 70, 62),
        text_muted=(125, 114, 102),
        accent=(188, 71, 43),
        rule_color=(206, 194, 174),
        grid_color=None,
        palette=(
            (196, 82, 46),   # terracotta
            (31, 108, 115),  # deep teal
            (196, 138, 42),  # ochre gold
            (45, 76, 112),   # slate navy
            (74, 124, 89),   # botanical sage
            (126, 68, 98),   # archival plum
            (154, 104, 62),  # burnt umber
            (62, 108, 138),  # prussian blue
            (166, 62, 72),   # madder crimson
            (94, 118, 76),   # olive moss
        ),
        ribbon_alpha=0.58,
        ribbon_focus_alpha=0.84,
        ribbon_dim_alpha=0.11,
        ribbon_edge_alpha=95,
        node_border_alpha=70,
        particle_glow=False,
        font_style="editorial",
        top_accent_bar=False,
        paper_grain=0.018,
        blueprint_grid=False,
        vignette_strength=0.08,
    ),
    "midnight-data": Theme(
        name="midnight-data",
        display_name="Midnight Data",
        description="Broadcast dark studio canvas with luminous glowing ribbons and particle streams.",
        is_dark=True,
        bg_primary=(11, 16, 30),
        bg_secondary=(18, 26, 48),
        surface_pill=(15, 23, 42),
        surface_pill_alpha=215,
        surface_pill_border=(51, 68, 102),
        text_primary=(241, 245, 249),
        text_secondary=(186, 198, 218),
        text_muted=(120, 138, 168),
        accent=(34, 211, 238),
        rule_color=(40, 54, 84),
        grid_color=(24, 34, 58),
        palette=(
            (34, 211, 238),  # electric cyan
            (59, 130, 246),  # cobalt blue
            (167, 139, 250), # neon violet
            (245, 158, 11),  # luminous amber
            (16, 185, 129),  # emerald
            (251, 113, 133), # coral rose
            (56, 189, 248),  # sky glow
            (250, 204, 21),  # solar yellow
            (192, 132, 252), # orchid
            (45, 212, 191),  # aqua teal
        ),
        ribbon_alpha=0.52,
        ribbon_focus_alpha=0.86,
        ribbon_dim_alpha=0.09,
        ribbon_edge_alpha=155,
        node_border_alpha=130,
        particle_glow=True,
        font_style="sans",
        top_accent_bar=False,
        paper_grain=0.0,
        blueprint_grid=False,
        vignette_strength=0.22,
    ),
    "economist-clean": Theme(
        name="economist-clean",
        display_name="Economist Clean",
        description="Crisp white financial-journalism styling with crimson masthead rule and slate precision.",
        is_dark=False,
        bg_primary=(255, 255, 255),
        bg_secondary=(247, 249, 251),
        surface_pill=(255, 255, 255),
        surface_pill_alpha=235,
        surface_pill_border=(210, 218, 226),
        text_primary=(17, 24, 39),
        text_secondary=(64, 76, 92),
        text_muted=(114, 126, 142),
        accent=(227, 18, 11),
        rule_color=(214, 221, 229),
        grid_color=None,
        palette=(
            (227, 18, 11),   # economist crimson
            (13, 59, 102),   # deep navy
            (46, 111, 149),  # steel blue
            (74, 144, 164),  # slate teal
            (212, 154, 42),  # warm gold
            (61, 72, 82),    # charcoal
            (130, 38, 89),   # burgundy
            (42, 133, 108),  # forest teal
            (184, 92, 56),   # rust
            (98, 116, 138),  # cool slate
        ),
        ribbon_alpha=0.52,
        ribbon_focus_alpha=0.84,
        ribbon_dim_alpha=0.10,
        ribbon_edge_alpha=80,
        node_border_alpha=60,
        particle_glow=False,
        font_style="economist",
        top_accent_bar=True,
        paper_grain=0.0,
        blueprint_grid=False,
        vignette_strength=0.0,
    ),
    "blueprint-tech": Theme(
        name="blueprint-tech",
        display_name="Blueprint Tech",
        description="Engineering cyanotype grid with technical monospace callouts and precision flow conduits.",
        is_dark=True,
        bg_primary=(10, 35, 66),
        bg_secondary=(7, 25, 48),
        surface_pill=(11, 39, 74),
        surface_pill_alpha=225,
        surface_pill_border=(62, 140, 206),
        text_primary=(232, 245, 255),
        text_secondary=(165, 208, 242),
        text_muted=(108, 162, 208),
        accent=(56, 189, 248),
        rule_color=(44, 102, 158),
        grid_color=(24, 66, 112),
        palette=(
            (56, 189, 248),  # blueprint cyan
            (250, 204, 21),  # draft amber
            (52, 211, 153),  # circuit mint
            (125, 211, 252), # ice blue
            (251, 146, 60),  # schematic orange
            (196, 181, 253), # telemetry lavender
            (103, 232, 249), # bright aqua
            (248, 113, 113), # alert coral
            (163, 230, 53),  # signal lime
            (147, 197, 253), # cobalt tint
        ),
        ribbon_alpha=0.50,
        ribbon_focus_alpha=0.85,
        ribbon_dim_alpha=0.10,
        ribbon_edge_alpha=170,
        node_border_alpha=165,
        particle_glow=True,
        font_style="blueprint",
        top_accent_bar=False,
        paper_grain=0.0,
        blueprint_grid=True,
        vignette_strength=0.16,
    ),
}

THEME_NAMES: tuple[str, ...] = tuple(THEMES.keys())


def get_theme(name: str) -> Theme:
    """Look up a theme by name (case-insensitive)."""
    key = name.strip().lower()
    if key not in THEMES:
        available = ", ".join(THEME_NAMES)
        raise ValueError(f"Unknown theme {name!r}. Available themes: {available}")
    return THEMES[key]
