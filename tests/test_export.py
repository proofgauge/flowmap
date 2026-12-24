"""Tests for PNG, GIF, MP4, and transparent WebM export pipelines."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PIL import Image

from flowmap.datasets import get_builtin_dataset
from flowmap.export import export_gif, export_mp4, export_png, export_webm
from flowmap.models import RenderConfig


def test_export_png(tmp_path: Path) -> None:
    ds = get_builtin_dataset("national-budget")
    out = tmp_path / "out.png"
    cfg = RenderConfig(width=640, height=360, theme="editorial-cream", supersample=1)
    export_png(ds, out, cfg)
    assert out.exists() and out.stat().st_size > 1000
    with Image.open(out) as im:
        assert im.size == (640, 360)


def test_export_gif(tmp_path: Path) -> None:
    ds = get_builtin_dataset("national-budget")
    out = tmp_path / "out.gif"
    cfg = RenderConfig(width=480, height=270, theme="midnight-data", supersample=1, fps=8, duration=0.6)
    export_gif(ds, out, cfg)
    assert out.exists() and out.stat().st_size > 1000
    with Image.open(out) as im:
        assert getattr(im, "n_frames", 1) >= 4


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_export_mp4(tmp_path: Path) -> None:
    ds = get_builtin_dataset("silk-road")
    out = tmp_path / "out.mp4"
    cfg = RenderConfig(width=480, height=270, theme="economist-clean", supersample=1, fps=10, duration=0.5)
    export_mp4(ds, out, cfg)
    assert out.exists() and out.stat().st_size > 2000


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_export_webm_alpha(tmp_path: Path) -> None:
    ds = get_builtin_dataset("national-budget")
    out = tmp_path / "out.webm"
    cfg = RenderConfig(
        width=480,
        height=270,
        theme="blueprint-tech",
        supersample=1,
        fps=8,
        duration=0.4,
        transparent=True,
    )
    export_webm(ds, out, cfg)
    assert out.exists() and out.stat().st_size > 1000
