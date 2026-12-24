"""Tests for the flowmap CLI."""

from __future__ import annotations

from pathlib import Path

from flowmap.cli import main


def test_cli_datasets() -> None:
    rc = main(["datasets"])
    assert rc == 0


def test_cli_themes() -> None:
    rc = main(["themes"])
    assert rc == 0


def test_cli_render_png_with_focus(tmp_path: Path) -> None:
    out = tmp_path / "focus.png"
    rc = main(
        [
            "render",
            "global-energy",
            "-o",
            str(out),
            "--theme",
            "blueprint-tech",
            "--focus",
            "Renewables",
            "--width",
            "640",
            "--height",
            "360",
            "--supersample",
            "1",
        ]
    )
    assert rc == 0
    assert out.exists() and out.stat().st_size > 1000


def test_cli_proof_sheet(tmp_path: Path) -> None:
    out = tmp_path / "sheet.png"
    rc = main(["proof-sheet", "-o", str(out), "--width", "1200", "--height", "740"])
    assert rc == 0
    assert out.exists() and out.stat().st_size > 5000
