"""2x supersampled CPU renderer for animated Sankey & alluvial flow diagrams."""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw

from flowmap.datasets import get_builtin_dataset
from flowmap.fonts import load_font
from flowmap.layout import compute_layout, find_focus_subgraph
from flowmap.models import FlowDataset, FlowNode, RenderConfig, RibbonGeometry, SankeyLayout
from flowmap.themes import RGB, Theme, get_theme


def _pixel_box(x0: float, y0: float, x1: float, y1: float) -> tuple[int, int, int, int]:
    # Pillow 10 can invert the one-pixel strip between the rounded caps
    # when its extent is fractional. Round only at the raster boundary.
    return round(x0), round(y0), round(x1), round(y1)


def _ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def _ease_in_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 4 * t * t * t if t < 0.5 else 1 - ((-2 * t + 2) ** 3) / 2


def _bezier_point(
    x0: float,
    y0: float,
    cx0: float,
    cy0: float,
    cx1: float,
    cy1: float,
    x1: float,
    y1: float,
    t: float,
) -> tuple[float, float]:
    u = 1.0 - t
    u2 = u * u
    t2 = t * t
    x = u2 * u * x0 + 3.0 * u2 * t * cx0 + 3.0 * u * t2 * cx1 + t2 * t * x1
    y = u2 * u * y0 + 3.0 * u2 * t * cy0 + 3.0 * u * t2 * cy1 + t2 * t * y1
    return (x, y)


def _blend_rgb(c0: RGB, c1: RGB, t: float) -> RGB:
    t = max(0.0, min(1.0, t))
    return (
        int(round(c0[0] + (c1[0] - c0[0]) * t)),
        int(round(c0[1] + (c1[1] - c0[1]) * t)),
        int(round(c0[2] + (c1[2] - c0[2]) * t)),
    )


def _desaturate(c: RGB, factor: float = 0.65) -> RGB:
    lum = 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]
    return (
        int(round(c[0] + (lum - c[0]) * factor)),
        int(round(c[1] + (lum - c[1]) * factor)),
        int(round(c[2] + (lum - c[2]) * factor)),
    )


def _make_background(
    width: int,
    height: int,
    theme: Theme,
    transparent: bool,
    scale: int,
) -> np.ndarray:
    """Create the high-res RGBA background canvas with theme texture/grid/vignette."""
    if transparent:
        return np.zeros((height, width, 4), dtype=np.uint8)

    yy = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None]
    xx = np.linspace(0.0, 1.0, width, dtype=np.float32)[None, :]

    c0 = np.array(theme.bg_primary, dtype=np.float32)
    c1 = np.array(theme.bg_secondary, dtype=np.float32)

    # Keep texture and vignette intermediates in short strips. A single
    # row-major noise stream preserves the grain across strip boundaries.
    canvas = np.empty((height, width, 4), dtype=np.uint8)
    canvas[:, :, 3] = 255
    rng = np.random.default_rng(42) if theme.paper_grain > 0 else None
    x_distance = ((xx - 0.5) * 1.15) ** 2
    step = max(1, 131072 // width)
    for top in range(0, height, step):
        rows = yy[top:top + step]
        weight = rows[:, :, None] * 0.55
        bg = c0[None, None, :] * (1.0 - weight) + c1[None, None, :] * weight
        if theme.vignette_strength > 0:
            dist2 = x_distance + ((rows - 0.48) * 1.25) ** 2
            vig = np.clip(1.0 - dist2 * theme.vignette_strength * 1.4, 0.72, 1.0)
            bg = bg * vig[:, :, None]
        if rng is not None:
            grain = rng.normal(0.0, 255.0 * theme.paper_grain, size=(len(rows), width, 1))
            bg = bg + grain.astype(np.float32)
        canvas[top:top + step, :, :3] = np.clip(bg, 0.0, 255.0).astype(np.uint8)

    # Theme-specific architectural details
    if theme.blueprint_grid and theme.grid_color is not None:
        minor = 20 * scale
        major = 80 * scale
        gc = np.array(theme.grid_color, dtype=np.float32)
        # Minor grid lines
        canvas[::minor, :, :3] = np.clip(canvas[::minor, :, :3] * 0.78 + gc * 0.22, 0, 255).astype(np.uint8)
        canvas[:, ::minor, :3] = np.clip(canvas[:, ::minor, :3] * 0.78 + gc * 0.22, 0, 255).astype(np.uint8)
        # Major grid lines
        gc_major = np.clip(gc * 1.45, 0, 255)
        canvas[::major, :, :3] = np.clip(canvas[::major, :, :3] * 0.58 + gc_major * 0.42, 0, 255).astype(np.uint8)
        canvas[:, ::major, :3] = np.clip(canvas[:, ::major, :3] * 0.58 + gc_major * 0.42, 0, 255).astype(np.uint8)
    elif theme.grid_color is not None and theme.name == "midnight-data":
        # Subtle horizontal broadcast scan grid
        step = 64 * scale
        gc = np.array(theme.grid_color, dtype=np.float32)
        canvas[::step, :, :3] = np.clip(canvas[::step, :, :3] * 0.75 + gc * 0.25, 0, 255).astype(np.uint8)

    if theme.top_accent_bar:
        bar_h = max(4, int(round(6 * scale)))
        canvas[:bar_h, :, 0] = theme.accent[0]
        canvas[:bar_h, :, 1] = theme.accent[1]
        canvas[:bar_h, :, 2] = theme.accent[2]

    return canvas


def _paint_mask(
    region: np.ndarray, mask: Image.Image, colors: np.ndarray, opacity: float | None = None
) -> None:
    """Blend only covered pixels, limiting temporary arrays to a strip of rows."""
    coverage = np.asarray(mask)
    step = max(1, 131072 // region.shape[1])
    for top in range(0, region.shape[0], step):
        tile = coverage[top:top + step]
        rows, cols = np.nonzero(tile)
        if not len(rows):
            continue
        target = region[top:top + step]
        pixels = target[rows, cols]
        src = tile[rows, cols, None].astype(np.float32)
        if opacity is None:
            src /= 255.0
        else:
            src *= opacity / 255.0
        dst = pixels[:, 3:4].astype(np.float32) / 255.0
        alpha = src + dst * (1.0 - src)
        rgb = (colors[cols] * src + pixels[:, :3] * dst * (1.0 - src)) / np.where(
            alpha > 1e-6, alpha, 1.0
        )
        pixels[:, :3] = np.clip(rgb, 0.0, 255.0).astype(np.uint8)
        pixels[:, 3:4] = np.clip(alpha * 255.0, 0.0, 255.0).astype(np.uint8)
        target[rows, cols] = pixels


def _composite_gradient_ribbon(
    canvas: np.ndarray,
    ribbon: RibbonGeometry,
    scale: int,
    t_reveal: float,
    alpha: float,
    edge_alpha: int,
    src_rgb: RGB,
    tgt_rgb: RGB,
) -> None:
    """Draw a smooth horizontal-gradient cubic Bézier ribbon with progressive draw-on reveal."""
    if t_reveal <= 0.002 or alpha <= 0.002:
        return

    x0 = ribbon.x0 * scale
    x1 = ribbon.x1 * scale
    y0_top = ribbon.y0_top * scale
    y0_bot = ribbon.y0_bot * scale
    y1_top = ribbon.y1_top * scale
    y1_bot = ribbon.y1_bot * scale

    dx = x1 - x0
    if dx <= 1.0:
        return
    cx0 = x0 + dx * 0.48
    cx1 = x1 - dx * 0.48

    steps = max(24, int(min(96, dx / 8.0)))
    ts = np.linspace(0.0, t_reveal, steps, dtype=np.float64)
    u = 1.0 - ts
    u2 = u * u
    t2 = ts * ts
    b0 = u2 * u
    b1 = 3.0 * u2 * ts
    b2 = 3.0 * u * t2
    b3 = t2 * ts

    xs = b0 * x0 + b1 * cx0 + b2 * cx1 + b3 * x1
    ys_top = b0 * y0_top + b1 * y0_top + b2 * y1_top + b3 * y1_top
    ys_bot = b0 * y0_bot + b1 * y0_bot + b2 * y1_bot + b3 * y1_bot

    pad = 3 * scale
    h_img, w_img = canvas.shape[:2]
    bx0 = max(0, int(math.floor(xs.min())) - pad)
    bx1 = min(w_img, int(math.ceil(xs.max())) + pad + 1)
    by0 = max(0, int(math.floor(min(ys_top.min(), ys_bot.min()))) - pad)
    by1 = min(h_img, int(math.ceil(max(ys_top.max(), ys_bot.max()))) + pad + 1)
    bw = bx1 - bx0
    bh = by1 - by0
    if bw <= 1 or bh <= 1:
        return

    # Build polygon coordinates relative to tight bbox
    top_pts = [(float(x - bx0), float(y - by0)) for x, y in zip(xs, ys_top, strict=True)]
    bot_pts = [(float(x - bx0), float(y - by0)) for x, y in zip(xs[::-1], ys_bot[::-1], strict=True)]
    poly = top_pts + bot_pts

    mask_img = Image.new("L", (bw, bh), 0)
    mdraw = ImageDraw.Draw(mask_img)
    mdraw.polygon(poly, fill=255)

    # Horizontal gradient from source_color -> target_color across full [x0, x1] span
    col_x = np.arange(bx0, bx1, dtype=np.float32)
    grad_t = np.clip((col_x - x0) / max(dx, 1.0), 0.0, 1.0)[:, None]  # (bw, 1)
    c0 = np.array(src_rgb, dtype=np.float32)[None, :]
    c1 = np.array(tgt_rgb, dtype=np.float32)[None, :]
    grad_rgb = c0 * (1.0 - grad_t) + c1 * grad_t  # (bw, 3)

    # Alpha-over composite onto RGBA canvas slice
    region = canvas[by0:by1, bx0:bx1]
    _paint_mask(region, mask_img, grad_rgb, alpha)

    # Crisp rim edge highlight along top and bottom curve
    if edge_alpha > 0 and len(top_pts) >= 2:
        edge_mask_img = Image.new("L", (bw, bh), 0)
        edraw = ImageDraw.Draw(edge_mask_img)
        edge_w = max(1, int(round(1.1 * scale)))
        edraw.line(top_pts, fill=edge_alpha, width=edge_w)
        edraw.line(bot_pts, fill=int(edge_alpha * 0.65), width=edge_w)
        rim_rgb = np.clip(grad_rgb * 1.18 + 22.0, 0.0, 255.0)
        _paint_mask(region, edge_mask_img, rim_rgb)


def _draw_particles(
    overlay: ImageDraw.ImageDraw,
    ribbons: list[RibbonGeometry],
    focused_ribbons: set[int],
    theme: Theme,
    scale: int,
    stage_reveals: list[float],
    phase: float,
    density: float,
    max_ribbon_value: float,
) -> None:
    """Draw animated luminous flow particles traveling smoothly along cubic Bézier ribbons."""
    for idx, r in enumerate(ribbons):
        if idx not in focused_ribbons:
            continue
        t_rev = stage_reveals[r.stage_span_index] if r.stage_span_index < len(stage_reveals) else 1.0
        if t_rev < 0.08:
            continue

        rel_val = r.link.value / max(max_ribbon_value, 1e-6)
        count = max(1, int(round((1.5 + rel_val * 3.5) * density)))
        ribbon_thick = max(2.0, min(r.y0_bot - r.y0_top, r.y1_bot - r.y1_top)) * scale
        radius = max(1.8 * scale, min(4.2 * scale, ribbon_thick * 0.16))

        # Deterministic phase offset per ribbon
        seed_bytes = hashlib.sha256(f"{r.source_node.name}->{r.target_node.name}".encode()).digest()
        base_off = (seed_bytes[0] / 255.0)
        lane_off = ((seed_bytes[1] / 255.0) - 0.5) * 0.45

        x0 = r.x0 * scale
        x1 = r.x1 * scale
        dx = x1 - x0
        cx0 = x0 + dx * 0.48
        cx1 = x1 - dx * 0.48
        ym0 = ((r.y0_top + r.y0_bot) * 0.5 + (r.y0_bot - r.y0_top) * lane_off * 0.5) * scale
        ym1 = ((r.y1_top + r.y1_bot) * 0.5 + (r.y1_bot - r.y1_top) * lane_off * 0.5) * scale

        for p_i in range(count):
            t = (base_off + phase + p_i / count) % 1.0
            if t > t_rev - 0.02:
                continue
            # Smooth fade in/out at endpoints
            fade = min(t / 0.12, (1.0 - t) / 0.12, 1.0)
            px, py = _bezier_point(x0, ym0, cx0, ym0, cx1, ym1, x1, ym1, t)
            c = _blend_rgb(r.source_color, r.target_color, t)

            if theme.particle_glow:
                # Outer soft halo + bright white-tinted core
                r_halo = radius * 2.2
                halo_a = int(round(75 * fade))
                overlay.ellipse(
                    (px - r_halo, py - r_halo, px + r_halo, py + r_halo),
                    fill=(c[0], c[1], c[2], halo_a),
                )
                core_c = (
                    min(255, int(c[0] * 0.4 + 165)),
                    min(255, int(c[1] * 0.4 + 165)),
                    min(255, int(c[2] * 0.4 + 165)),
                    int(round(235 * fade)),
                )
                overlay.ellipse(
                    (px - radius, py - radius, px + radius, py + radius),
                    fill=core_c,
                )
            else:
                # Crisp documentary bead with subtle light rim
                core_c = (
                    min(255, int(c[0] * 0.55 + 120)),
                    min(255, int(c[1] * 0.55 + 120)),
                    min(255, int(c[2] * 0.55 + 120)),
                    int(round(215 * fade)),
                )
                overlay.ellipse(
                    (px - radius, py - radius, px + radius, py + radius),
                    fill=core_c,
                    outline=(c[0], c[1], c[2], int(round(230 * fade))),
                    width=max(1, scale),
                )


@dataclass(slots=True)
class _LabelBox:
    node: FlowNode
    title: str
    meta: str
    ideal_y: float
    y: float
    height: float
    width: float
    align: str  # "left" | "right"
    x_anchor: float
    needs_pill: bool


def _compact_labels(
    boxes: list[_LabelBox],
    draw: ImageDraw.ImageDraw,
    style: str,
    span: float,
    max_width: float,
    scale: int,
    padding: int,
):
    """Keep dense columns legible with one line per node, including requested values."""
    pitch = span / len(boxes)
    gap = scale
    text_width = max_width - (2 * padding if boxes[0].needs_pill else 0)
    rows = [f"{b.title}  {b.meta}" if b.meta else b.title for b in boxes]
    start = min(int(pitch - gap), 16 * scale)
    for size in range(start, 8 * scale - 1, -1):
        font = load_font(style, "label_bold", size)
        dimensions = [_text_size(draw, text, font) for text in rows]
        if any(h > pitch - gap for _, h in dimensions):
            continue
        if any(w > text_width for w, _ in dimensions):
            continue
        for b, text, (width, height) in zip(boxes, rows, dimensions, strict=True):
            center = b.ideal_y + b.height / 2
            b.height = height
            b.width = width + (2 * padding if b.needs_pill else 0)
            b.ideal_y = b.y = center - height / 2
            b.title = text
            b.meta = ""
        return font, gap
    raise ValueError(
        "Labels do not fit. Increase the output dimensions, shorten names, "
        "or disable values or percentages."
    )


def _resolve_label_collisions(
    boxes: list[_LabelBox],
    min_y: float,
    max_y: float,
    min_gap: float,
) -> None:
    """Guarantee zero label overlap within a stage column."""
    if not boxes:
        return
    boxes.sort(key=lambda b: b.ideal_y)
    # Top-down separation
    boxes[0].y = max(min_y, boxes[0].ideal_y)
    for i in range(1, len(boxes)):
        prev = boxes[i - 1]
        min_next = prev.y + prev.height + min_gap
        boxes[i].y = max(boxes[i].ideal_y, min_next)

    # Bottom-up clamp
    overflow = (boxes[-1].y + boxes[-1].height) - max_y
    if overflow > 0:
        boxes[-1].y -= overflow
        for i in range(len(boxes) - 2, -1, -1):
            max_prev = boxes[i + 1].y - min_gap - boxes[i].height
            if boxes[i].y > max_prev:
                boxes[i].y = max_prev

    if boxes[0].y < min_y:
        shift = min_y - boxes[0].y
        for b in boxes:
            b.y += shift


def _text_size(draw: ImageDraw.ImageDraw, text: str, font: object) -> tuple[int, int]:
    bbox = draw.textbbox((0, 0), text, font=font)
    return (bbox[2] - bbox[0], bbox[3])


def render_frame(
    dataset: FlowDataset,
    config: RenderConfig | None = None,
    *,
    layout: SankeyLayout | None = None,
    progress: float = 1.0,
    particle_phase: float = 0.0,
) -> Image.Image:
    """Render a single 2x supersampled Sankey frame as a PIL RGBA/RGB Image."""
    cfg = config or RenderConfig()
    theme = get_theme(cfg.theme)
    s = max(1, int(cfg.supersample))
    w_out, h_out = cfg.width, cfg.height
    w, h = w_out * s, h_out * s

    lay = layout or compute_layout(dataset, theme, width=w_out, height=h_out)
    focused_nodes, focused_ribbons = find_focus_subgraph(lay, cfg.focus_node)
    has_focus = bool(cfg.focus_node and cfg.focus_node.strip())

    # Stage reveal timing: left-to-right staggered cascade across stages
    num_spans = max(lay.num_stages - 1, 1)
    stage_reveals: list[float] = []
    for sp in range(num_spans):
        if progress >= 1.0:
            stage_reveals.append(1.0)
        else:
            # Overlap stage reveals slightly for fluid documentary cadence
            span_start = (sp / num_spans) * 0.72
            span_dur = max(0.28, 1.0 / num_spans * 1.15)
            local_t = (progress - span_start) / span_dur
            stage_reveals.append(_ease_in_out_cubic(local_t))

    node_reveals: list[float] = []
    for st in range(lay.num_stages):
        if progress >= 1.0:
            node_reveals.append(1.0)
        elif st == 0:
            node_reveals.append(_ease_out_cubic(progress / 0.18))
        else:
            # Node fades in as incoming ribbons reach it
            prev_rev = stage_reveals[min(st - 1, num_spans - 1)]
            node_reveals.append(_ease_out_cubic((prev_rev - 0.55) / 0.45))

    # 1. Background canvas
    canvas = _make_background(w, h, theme, transparent=cfg.transparent, scale=s)

    # 2. Gradient cubic Bézier ribbons
    base_alpha = cfg.ribbon_opacity if cfg.ribbon_opacity is not None else theme.ribbon_alpha
    for idx, ribbon in enumerate(lay.ribbons):
        is_focused = idx in focused_ribbons
        t_rev = stage_reveals[min(ribbon.stage_span_index, num_spans - 1)]
        if has_focus:
            r_alpha = theme.ribbon_focus_alpha if is_focused else theme.ribbon_dim_alpha
            edge_a = theme.ribbon_edge_alpha if is_focused else 0
            c_src = ribbon.source_color if is_focused else _desaturate(ribbon.source_color, 0.75)
            c_tgt = ribbon.target_color if is_focused else _desaturate(ribbon.target_color, 0.75)
        else:
            r_alpha = base_alpha
            edge_a = theme.ribbon_edge_alpha
            c_src = ribbon.source_color
            c_tgt = ribbon.target_color

        _composite_gradient_ribbon(
            canvas=canvas,
            ribbon=ribbon,
            scale=s,
            t_reveal=t_rev,
            alpha=r_alpha,
            edge_alpha=edge_a,
            src_rgb=c_src,
            tgt_rgb=c_tgt,
        )

    img = Image.fromarray(canvas, mode="RGBA")
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # 3. Animated flow particles
    if cfg.particles and lay.ribbons:
        max_val = max(r.link.value for r in lay.ribbons)
        _draw_particles(
            overlay=draw,
            ribbons=lay.ribbons,
            focused_ribbons=focused_ribbons,
            theme=theme,
            scale=s,
            stage_reveals=stage_reveals,
            phase=particle_phase,
            density=cfg.particle_density,
            max_ribbon_value=max_val,
        )

    # 4. Crisp node bars (with subtle dark-mode bloom & rounded caps)
    radius_node = max(2, int(round(3.5 * s)))
    for fn in lay.nodes.values():
        n_rev = node_reveals[fn.stage]
        if n_rev <= 0.01:
            continue
        is_focused = fn.name in focused_nodes
        nx0 = fn.x * s
        ny0 = fn.y * s
        nx1 = (fn.x + fn.width) * s
        ny1 = (fn.y + fn.height) * s

        c = fn.color if (not has_focus or is_focused) else _desaturate(fn.color, 0.72)
        node_alpha = int(round((255 if (not has_focus or is_focused) else 95) * n_rev))

        # Subtle glow behind focused/dark-theme nodes
        if theme.particle_glow and (not has_focus or is_focused):
            glow_pad = 3 * s
            draw.rounded_rectangle(
                _pixel_box(nx0 - glow_pad, ny0 - glow_pad, nx1 + glow_pad, ny1 + glow_pad),
                radius=radius_node + glow_pad,
                fill=(c[0], c[1], c[2], int(round(48 * n_rev))),
            )

        border_c = (
            min(255, c[0] + 45) if theme.is_dark else max(0, c[0] - 35),
            min(255, c[1] + 45) if theme.is_dark else max(0, c[1] - 35),
            min(255, c[2] + 45) if theme.is_dark else max(0, c[2] - 35),
            int(round(theme.node_border_alpha * n_rev)),
        )
        draw.rounded_rectangle(
            _pixel_box(nx0, ny0, nx1, ny1),
            radius=radius_node,
            fill=(c[0], c[1], c[2], node_alpha),
            outline=border_c,
            width=max(1, s),
        )

    # 5. Typography scale proportional to canvas height
    base_scale = min(w_out / 1600.0, h_out / 900.0)
    f_title = load_font(theme.font_style, "title", int(round(36 * base_scale * s)))
    f_sub = load_font(theme.font_style, "subtitle", int(round(17.5 * base_scale * s)))
    f_stage = load_font(theme.font_style, "mono", int(round(13.5 * base_scale * s)))
    f_label = load_font(theme.font_style, "label_bold", int(round(17.5 * base_scale * s)))
    f_meta = load_font(theme.font_style, "label_regular", int(round(14 * base_scale * s)))
    f_footer = load_font(theme.font_style, "label_regular", int(round(13.5 * base_scale * s)))

    # 6. Title block & masthead
    pad_x = int(round(w_out * 0.042 * s))
    top_y = int(round((24 if theme.top_accent_bar else 22) * base_scale * s))
    if theme.top_accent_bar:
        # Signature Economist crimson tag above title
        tag_w = int(round(44 * base_scale * s))
        tag_h = int(round(5 * base_scale * s))
        draw.rectangle((pad_x, top_y, pad_x + tag_w, top_y + tag_h), fill=(*theme.accent, 255))
        top_y += tag_h + int(round(8 * base_scale * s))

    draw.text((pad_x, top_y), dataset.title, font=f_title, fill=(*theme.text_primary, 255))
    _, title_h = _text_size(draw, dataset.title, f_title)

    if dataset.subtitle:
        sub_y = top_y + title_h + int(round(8 * base_scale * s))
        draw.text((pad_x, sub_y), dataset.subtitle, font=f_sub, fill=(*theme.text_secondary, 235))

    # Focus badge in top-right if focus mode is active
    if has_focus:
        badge_text = f"FOCUS PATH: {cfg.focus_node.upper()}"
        bw_t, bh_t = _text_size(draw, badge_text, f_stage)
        bp_x = int(round(12 * base_scale * s))
        bp_y = int(round(6 * base_scale * s))
        bx1 = w - pad_x
        bx0 = bx1 - bw_t - bp_x * 2
        by0 = top_y + int(round(4 * base_scale * s))
        by1 = by0 + bh_t + bp_y * 2
        draw.rounded_rectangle(
            _pixel_box(bx0, by0, bx1, by1),
            radius=int(round(4 * s)),
            fill=(*theme.accent, 38),
            outline=(*theme.accent, 210),
            width=max(1, s),
        )
        draw.text((bx0 + bp_x, by0 + bp_y - s), badge_text, font=f_stage, fill=(*theme.accent, 255))

    # Subtle horizontal rule separating header from plot
    header_rule_y = int(round(lay.plot_top * s - 38 * base_scale * s))
    draw.line(
        (pad_x, header_rule_y, w - pad_x, header_rule_y),
        fill=(*theme.rule_color, 160),
        width=max(1, s),
    )

    # 7. Stage column headers
    if cfg.show_stage_headers:
        header_y = int(round(lay.plot_top * s - 26 * base_scale * s))
        for s_idx, col in enumerate(lay.stages):
            if not col:
                continue
            label = lay.stage_labels[s_idx].upper()
            tw, _ = _text_size(draw, label, f_stage)
            cx = (col[0].x + col[0].width * 0.5) * s
            if s_idx == 0:
                tx = col[0].x * s - tw + col[0].width * s
                tx = max(pad_x, tx)
            elif s_idx == lay.num_stages - 1:
                tx = col[0].x * s
                tx = min(w - pad_x - tw, tx)
            else:
                tx = cx - tw * 0.5
            draw.text((tx, header_y), label, font=f_stage, fill=(*theme.text_muted, 235))

    # 8. Non-overlapping node labels with leader ticks & frosted intermediate pills
    label_gap_x = int(round(11 * base_scale * s))
    min_label_vgap = max(4.0 * s, 5.5 * base_scale * s)
    pill_px = int(round(7 * base_scale * s))
    pill_py = int(round(4 * base_scale * s))

    for s_idx, col in enumerate(lay.stages):
        n_rev = node_reveals[s_idx]
        if n_rev <= 0.05:
            continue
        label_font = f_label
        pad_y = pill_py
        is_first = s_idx == 0
        is_last = s_idx == lay.num_stages - 1
        boxes: list[_LabelBox] = []

        for fn in col:
            parts: list[str] = []
            if cfg.show_values:
                parts.append(dataset.format_value(fn.value))
            if cfg.show_percentages:
                pct = fn.share * 100.0
                parts.append(f"{pct:.1f}%" if pct < 10 else f"{pct:.0f}%")
            meta = " · ".join(parts)

            tw1, th1 = _text_size(draw, fn.name, label_font)
            tw2, th2 = _text_size(draw, meta, f_meta) if meta else (0, 0)
            line_gap = int(round(3 * base_scale * s)) if meta else 0
            box_w = max(tw1, tw2) + (pill_px * 2 if (not is_first and not is_last) else 0)
            box_h = th1 + (line_gap + th2 if meta else 0) + (pill_py * 2 if (not is_first and not is_last) else 0)

            ideal_y = fn.y_center * s - box_h * 0.5
            if is_first:
                align = "right"
                x_anchor = fn.x * s - label_gap_x
                needs_pill = False
            elif is_last:
                align = "left"
                x_anchor = (fn.x + fn.width) * s + label_gap_x
                needs_pill = False
            else:
                align = "left"
                x_anchor = (fn.x + fn.width) * s + int(round(9 * base_scale * s))
                needs_pill = True

            boxes.append(
                _LabelBox(
                    node=fn,
                    title=fn.name,
                    meta=meta,
                    ideal_y=ideal_y,
                    y=ideal_y,
                    height=float(box_h),
                    width=float(box_w),
                    align=align,
                    x_anchor=x_anchor,
                    needs_pill=needs_pill,
                )
            )

        top = lay.plot_top * s - 4 * s
        bottom = lay.plot_bottom * s + 6 * s
        gap = min_label_vgap
        if boxes and sum(b.height for b in boxes) + (len(boxes) - 1) * gap > bottom - top:
            if is_first:
                available = boxes[0].x_anchor - 2 * s
            elif is_last:
                available = w - boxes[0].x_anchor - 2 * s
            else:
                following = next((stage[0].x for stage in lay.stages[s_idx + 1:] if stage), lay.plot_right)
                available = following * s - boxes[0].x_anchor - 2 * s
            label_font, gap = _compact_labels(
                boxes, draw, theme.font_style, bottom - top, available, s, pill_px
            )
            pad_y = 0
        _resolve_label_collisions(boxes, min_y=top, max_y=bottom, min_gap=gap)

        for b in boxes:
            is_focused = b.node.name in focused_nodes
            text_alpha = int(round((255 if (not has_focus or is_focused) else 85) * n_rev))
            meta_alpha = int(round((215 if (not has_focus or is_focused) else 65) * n_rev))

            tw1, th1 = _text_size(draw, b.title, label_font)
            tw2, _ = _text_size(draw, b.meta, f_meta) if b.meta else (0, 0)
            line_gap = int(round(3 * base_scale * s)) if b.meta else 0

            # Leader tick if collision avoidance shifted the label away from node center
            node_cy = b.node.y_center * s
            label_cy = b.y + b.height * 0.5
            if abs(label_cy - node_cy) > 6 * s:
                if b.align == "right":
                    lx0 = b.node.x * s - 2 * s
                    lx1 = b.x_anchor + 3 * s
                else:
                    lx0 = (b.node.x + b.node.width) * s + 2 * s
                    lx1 = b.x_anchor - 3 * s
                draw.line(
                    (lx0, node_cy, lx1, label_cy),
                    fill=(*theme.rule_color, int(round(170 * n_rev))),
                    width=max(1, s),
                )

            if b.needs_pill:
                px0 = b.x_anchor
                py0 = b.y
                px1 = b.x_anchor + b.width
                py1 = b.y + b.height
                pill_a = int(round(theme.surface_pill_alpha * (1.0 if (not has_focus or is_focused) else 0.25) * n_rev))
                border_a = int(round(150 * (1.0 if (not has_focus or is_focused) else 0.22) * n_rev))
                draw.rounded_rectangle(
                    _pixel_box(px0, py0, px1, py1),
                    radius=int(round(4 * base_scale * s)),
                    fill=(*theme.surface_pill, pill_a),
                    outline=(*theme.surface_pill_border, border_a),
                    width=max(1, s),
                )
                tx1 = px0 + pill_px
                tx2 = px0 + pill_px
                ty1 = py0 + pad_y
            elif b.align == "right":
                tx1 = b.x_anchor - tw1
                tx2 = b.x_anchor - tw2
                ty1 = b.y
            else:
                tx1 = b.x_anchor
                tx2 = b.x_anchor
                ty1 = b.y

            draw.text((tx1, ty1), b.title, font=label_font, fill=(*theme.text_primary, text_alpha))
            if b.meta:
                draw.text(
                    (tx2, ty1 + th1 + line_gap),
                    b.meta,
                    font=f_meta,
                    fill=(*theme.text_secondary, meta_alpha),
                )

    # 9. Footer / source note + blueprint registration marks
    footer_y = int(round(h - 32 * base_scale * s))
    if dataset.source_note:
        draw.text((pad_x, footer_y), dataset.source_note, font=f_footer, fill=(*theme.text_muted, 220))

    brand_tag = f"flowmap · {theme.display_name}"
    bw_b, _ = _text_size(draw, brand_tag, f_footer)
    draw.text((w - pad_x - bw_b, footer_y), brand_tag, font=f_footer, fill=(*theme.text_muted, 185))

    if theme.blueprint_grid and not cfg.transparent:
        # Crisp corner crosshairs for engineering blueprint authenticity
        m = int(round(16 * s))
        arm = int(round(10 * s))
        rc = (*theme.accent, 140)
        for cx, cy in ((m, m), (w - m, m), (m, h - m), (w - m, h - m)):
            draw.line((cx - arm, cy, cx + arm, cy), fill=rc, width=max(1, s))
            draw.line((cx, cy - arm, cx, cy + arm), fill=rc, width=max(1, s))

    composed = Image.alpha_composite(img, overlay)
    if s > 1:
        composed = composed.resize((w_out, h_out), Image.Resampling.LANCZOS)

    if cfg.transparent:
        return composed
    return composed.convert("RGB")


def render_proof_sheet(
    width: int = 2400,
    height: int = 1480,
) -> Image.Image:
    """Render a 2x2 high-res showcase of all 4 themes across multi-stage datasets & focus mode."""
    sheet = Image.new("RGB", (width, height), (14, 17, 24))
    draw = ImageDraw.Draw(sheet)

    margin = 36
    header_h = 96
    gap = 26
    cap_h = 28
    panel_w = (width - margin * 2 - gap) // 2
    panel_h = (height - header_h - margin - gap - cap_h * 2) // 2

    f_head = load_font("sans", "title", 34)
    f_sub = load_font("sans", "subtitle", 16)
    f_cap = load_font("blueprint", "mono", 14)

    draw.text(
        (margin, 22),
        "flowmap v1.0.0 — Broadcast Sankey & Alluvial Proof Sheet",
        font=f_head,
        fill=(242, 246, 252),
    )
    draw.text(
        (margin, 64),
        "2x supersampled cubic Bézier gradient ribbons · 4 studio themes · crossing minimization · single-path focus mode",
        font=f_sub,
        fill=(152, 166, 188),
    )

    panels = [
        (
            get_builtin_dataset("national-budget"),
            RenderConfig(width=panel_w, height=panel_h, theme="editorial-cream", supersample=2, particles=True),
            "01 / EDITORIAL-CREAM · National Budget (3-stage)",
        ),
        (
            get_builtin_dataset("global-energy"),
            RenderConfig(width=panel_w, height=panel_h, theme="midnight-data", supersample=2, particles=True),
            "02 / MIDNIGHT-DATA · Global Energy Flow (4-stage)",
        ),
        (
            get_builtin_dataset("silk-road"),
            RenderConfig(width=panel_w, height=panel_h, theme="economist-clean", supersample=2, particles=True),
            "03 / ECONOMIST-CLEAN · Silk Road Trade (4-stage)",
        ),
        (
            get_builtin_dataset("global-energy"),
            RenderConfig(
                width=panel_w,
                height=panel_h,
                theme="blueprint-tech",
                supersample=2,
                particles=True,
                focus_node="Renewables",
            ),
            "04 / BLUEPRINT-TECH · Focus Path Mode (Renewables)",
        ),
    ]

    for idx, (ds, cfg, caption) in enumerate(panels):
        row = idx // 2
        col = idx % 2
        x = margin + col * (panel_w + gap)
        y_cap = header_h + row * (panel_h + cap_h + gap)
        y = y_cap + cap_h
        draw.text((x + 2, y_cap + 4), caption, font=f_cap, fill=(182, 200, 226))
        frame = render_frame(ds, cfg, progress=1.0, particle_phase=0.32)
        sheet.paste(frame, (x, y))
        draw.rectangle(
            (x - 1, y - 1, x + panel_w, y + panel_h),
            outline=(58, 70, 92),
            width=2,
        )

    return sheet
