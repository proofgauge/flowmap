"""Tests for 2x supersampled rendering, themes, animation progress, and transparency."""

from __future__ import annotations

import numpy as np
import pytest

from flowmap.datasets import get_builtin_dataset
from flowmap.models import RenderConfig
from flowmap.renderer import render_frame, render_proof_sheet
from flowmap.themes import THEME_NAMES, get_theme, hex_to_rgb


def test_all_four_themes_registered() -> None:
    assert set(THEME_NAMES) == {
        "editorial-cream",
        "midnight-data",
        "economist-clean",
        "blueprint-tech",
    }
    for name in THEME_NAMES:
        t = get_theme(name)
        assert len(t.palette) >= 6


def test_hex_to_rgb() -> None:
    assert hex_to_rgb("#ff8800") == (255, 136, 0)
    assert hex_to_rgb("0f8") == (0, 255, 136)
    with pytest.raises(ValueError):
        hex_to_rgb("invalid")


@pytest.mark.parametrize("theme_name", THEME_NAMES)
def test_render_frame_all_themes(theme_name: str) -> None:
    ds = get_builtin_dataset("national-budget")
    cfg = RenderConfig(width=800, height=450, theme=theme_name, supersample=2, particles=True)
    img = render_frame(ds, cfg, progress=1.0, particle_phase=0.25)
    assert img.size == (800, 450)
    assert img.mode == "RGB"
    arr = np.asarray(img)
    assert arr.std() > 15.0


def test_render_frame_progressive_reveal_changes_pixels() -> None:
    ds = get_builtin_dataset("silk-road")
    cfg = RenderConfig(width=640, height=360, theme="midnight-data", supersample=1)
    f0 = np.asarray(render_frame(ds, cfg, progress=0.05, particle_phase=0.0), dtype=np.int16)
    f5 = np.asarray(render_frame(ds, cfg, progress=0.5, particle_phase=0.3), dtype=np.int16)
    f1 = np.asarray(render_frame(ds, cfg, progress=1.0, particle_phase=0.6), dtype=np.int16)
    assert np.abs(f5 - f0).mean() > 1.0
    assert np.abs(f1 - f5).mean() > 1.0


def test_render_frame_transparent_alpha() -> None:
    ds = get_builtin_dataset("national-budget")
    cfg = RenderConfig(width=640, height=360, theme="midnight-data", supersample=1, transparent=True)
    img = render_frame(ds, cfg, progress=1.0)
    assert img.mode == "RGBA"
    alpha = np.asarray(img)[:, :, 3]
    assert alpha[0, 0] == 0
    assert alpha.max() == 255


def test_render_frame_focus_mode_differs_from_unfocused() -> None:
    ds = get_builtin_dataset("global-energy")
    cfg_all = RenderConfig(width=640, height=360, theme="blueprint-tech", supersample=1)
    cfg_foc = RenderConfig(width=640, height=360, theme="blueprint-tech", supersample=1, focus_node="Renewables")
    img_all = np.asarray(render_frame(ds, cfg_all), dtype=np.int16)
    img_foc = np.asarray(render_frame(ds, cfg_foc), dtype=np.int16)
    assert np.abs(img_all - img_foc).mean() > 3.0


def test_render_proof_sheet_compact() -> None:
    sheet = render_proof_sheet(width=1200, height=740)
    assert sheet.size == (1200, 740)
    assert sheet.mode == "RGB"
