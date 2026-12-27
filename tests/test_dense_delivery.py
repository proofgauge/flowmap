"""Regression coverage for busy diagrams, tabular data and real outputs."""

import json
import shutil
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

import flowmap.export as writer
from flowmap.cli import main
from flowmap.datasets import dataset_to_csv, load_csv_text, load_dataset, load_json_text
from flowmap.layout import compute_layout
from flowmap.models import FlowDataset, FlowLink, RenderConfig
from flowmap.renderer import render_frame
from flowmap.themes import get_theme

THEME = get_theme("editorial-cream")
HEADER = "source,target,value\n"


def sources(count=48, *, first=1):
    return load_csv_text(
        HEADER + "".join(f"S{i:02},Total,{first if not i else 1}\n" for i in range(count))
    )


@pytest.mark.parametrize("first", [1, 10**6, 10**-7])
@pytest.mark.parametrize("count,height", [(48, 720), (36, 360), (110, 360), (1, 200)])
def test_all_nodes_and_ports_stay_in_bounds(count, height, first):
    layout = compute_layout(sources(count, first=first), THEME, 1280, height)
    for stage in layout.stages:
        edge = layout.plot_top
        for node in stage:
            assert edge - 1e-6 <= node.y
            assert node.height >= 1 - 1e-6
            assert node.y + node.height <= layout.plot_bottom + 1e-6
            edge = node.y + node.height + 1
    for band in layout.ribbons:
        for node, lo, hi in [
            (band.source_node, band.y0_top, band.y0_bot),
            (band.target_node, band.y1_top, band.y1_bot),
        ]:
            assert node.y - 1e-6 <= lo <= hi <= node.y + node.height + 1e-6


@pytest.mark.parametrize("supersample", [1, 2])
def test_all_48_labels_keep_their_values_and_do_not_overlap(monkeypatch, supersample):
    painted = []
    original = ImageDraw.ImageDraw.text

    def capture(draw, xy, text, *args, **kwargs):
        if text.startswith("S") and text[1:3].isdigit():
            painted.append((text, draw.textbbox(xy, text, font=kwargs["font"])))
        return original(draw, xy, text, *args, **kwargs)

    monkeypatch.setattr(ImageDraw.ImageDraw, "text", capture)
    image = render_frame(
        sources(), RenderConfig(width=1280, height=720, supersample=supersample, particles=False)
    )
    assert image.size == (1280, 720)
    assert [name for name, _ in painted] == [f"S{i:02}  1 · 2.1%" for i in range(48)]
    floor = 0
    for _, (x0, y0, x1, y1) in painted:
        assert 0 < x0 < x1 < 1280 * supersample
        assert floor <= y0 < y1 < 720 * supersample
        floor = y1


def test_same_link_object_gets_two_distinct_bands():
    link = FlowLink("A", "B", 2)
    layout = compute_layout(FlowDataset("Title", [link, link]), THEME)
    a, b = layout.ribbons
    assert a.y0_top == pytest.approx(a.source_node.y)
    assert a.y0_bot == pytest.approx(b.y0_top)
    assert a.y1_bot == pytest.approx(b.y1_top)
    assert b.y1_bot == pytest.approx(b.target_node.y + b.target_node.height)


@pytest.mark.parametrize("text", ["A,B,1\nB,A,1", "X,A,2\nA,B,2\nB,C,2\nC,A,2"])
def test_cycles_are_reported(text):
    with pytest.raises(ValueError, match="Cycle"):
        compute_layout(load_csv_text(HEADER + text), THEME)


def test_many_steps_or_rows_need_room():
    ds = FlowDataset("Path", [FlowLink(str(i), str(i + 1), 1) for i in range(40)])
    layout = compute_layout(ds, THEME, 320, 180)
    assert all(b.x1 > b.x0 for b in layout.ribbons)
    with pytest.raises(ValueError, match="width"):
        compute_layout(ds, THEME, 80, 180)
    with pytest.raises(ValueError, match="height"):
        compute_layout(sources(80), THEME, 320, 180)


def test_do_not_publish_when_labels_would_be_unreadable(tmp_path):
    out = tmp_path / "chart.png"
    out.write_bytes(b"previous")
    with pytest.raises(ValueError, match="Labels"):
        writer.export_png(
            sources(40), out, RenderConfig(width=640, height=360, supersample=1, particles=False)
        )
    assert out.read_bytes() == b"previous"


@pytest.mark.parametrize("text", ["A,T,1e308\nB,T,1e308", "A,B,1e308", "A,B,1e-314"])
def test_overflow_and_underflow_rejected(text):
    with pytest.raises(ValueError, match="Flow"):
        compute_layout(load_csv_text(HEADER + text), THEME)


@pytest.mark.parametrize(
    "text",
    ["source,target,value,VaLue\nA,B,1,2", HEADER + "A,B,1,000", "source,target,  ,value\nA,B,x,1"],
)
def test_ambiguous_csv(text):
    with pytest.raises(ValueError, match="CSV"):
        load_csv_text(text)


def test_bom_and_optional_colors_roundtrip():
    dataset = load_csv_text(
        '\ufeffsource,target,value,stage,color\n"A,1",B,13.5,0,#11AABB\nB,C,3,,'
    )
    assert load_csv_text(dataset_to_csv(dataset)).links == dataset.links


@pytest.mark.parametrize(
    "change",
    [
        {"value": True},
        {"target": None},
        {"stage": 1.9},
        {"source": []},
        {"value": {}},
        {"stage": False},
    ],
)
def test_bad_json_links(change):
    with pytest.raises(ValueError):
        load_json_text(json.dumps({"links": [dict(source="A", target="B", value=1) | change]}))


@pytest.mark.parametrize("loader", ["csv", "json"])
@pytest.mark.parametrize("name", ["png", "gif", "mp4", "webm"])
@pytest.mark.parametrize("missing", [False, True])
def test_aliased_input_rejected_before_rendering(tmp_path, monkeypatch, name, loader, missing):
    source = tmp_path / f"原本.{loader}"
    text = (
        HEADER + "A,B,1" if loader == "csv" else '{"links":[{"source":"A","target":"B","value":1}]}'
    )
    source.write_text(text, encoding="utf-8-sig")
    before = source.read_bytes()
    dataset = load_dataset(source)
    out = tmp_path / f"output.{name}"
    try:
        out.hardlink_to(source)
    except OSError:
        pytest.skip("Hard links not supported")
    monkeypatch.setattr(
        writer, "_require_ffmpeg", lambda: pytest.fail("should fail before encoding")
    )
    monkeypatch.setattr(
        writer, "render_frame", lambda *a, **kw: pytest.fail("should fail before rendering")
    )
    destination = tmp_path / "new" / ".." / out.name if missing else out
    with pytest.raises(ValueError, match="input"):
        getattr(writer, "export_" + name)(dataset, destination)
    assert not (tmp_path / "new").exists()
    assert out.samefile(source) and out.read_bytes() == before


@pytest.mark.parametrize("missing", [False, True])
def test_cli_alias_is_a_usage_error(tmp_path, capsys, missing):
    source = tmp_path / "input.png"
    source.write_text(HEADER + "A,B,1", encoding="utf8")
    before = source.read_bytes()
    out = tmp_path / "new" / ".." / source.name if missing else source
    with pytest.raises(SystemExit) as exc:
        main(["render", str(source), "-o", str(out)])
    assert exc.value.code == 2 and "input" in capsys.readouterr().err
    assert source.read_bytes() == before
    assert not (tmp_path / "new").exists()


def test_real_parent_of_directory_symlink_is_respected(tmp_path, monkeypatch):
    source = tmp_path / "input.png"
    source.write_text(HEADER + "A,B,1", encoding="utf8")
    folder = tmp_path / "outside" / "sub"
    folder.mkdir(parents=True)
    link = tmp_path / "link"
    try:
        link.symlink_to(folder, target_is_directory=True)
    except OSError:
        pytest.skip("Directory symlinks not supported")
    monkeypatch.setattr(writer, "render_frame", lambda *a, **kw: Image.new("RGB", (4, 3)))
    out = link / ".." / "new" / ".." / source.name
    writer.export_png(load_dataset(source), out)
    assert (folder.parent / source.name).read_bytes().startswith(b"\x89PNG")
    assert source.read_text(encoding="utf8") == HEADER + "A,B,1"


def test_input_hard_link_created_during_render_is_protected(tmp_path, monkeypatch):
    source = tmp_path / "input.csv"
    source.write_text(HEADER + "A,B,1", encoding="utf8")
    out = tmp_path / "render.png"

    def render(*args, **kwargs):
        try:
            out.hardlink_to(source)
        except OSError:
            pytest.skip("Hard links not supported")
        return Image.new("RGB", (4, 3))

    monkeypatch.setattr(writer, "render_frame", render)
    with pytest.raises(ValueError, match="input"):
        writer.export_png(load_dataset(source), out)
    assert out.samefile(source)
    assert not list(tmp_path.glob(".flowmap-*"))


def test_interrupted_sheet_keeps_file(tmp_path, monkeypatch):
    out = tmp_path / "sheet.png"
    out.write_bytes(b"approved")
    monkeypatch.setattr("flowmap.cli.render_proof_sheet", lambda **kw: Image.new("RGB", (10, 10)))

    def interrupt(self, path, *args, **kw):
        Path(path).write_bytes(b"partial")
        raise OSError("disk full")

    monkeypatch.setattr(Image.Image, "save", interrupt)
    with pytest.raises(SystemExit) as exc:
        main(["proof-sheet", "-o", str(out)])
    assert exc.value.code == 2 and out.read_bytes() == b"approved"


@pytest.mark.parametrize(
    "fps,duration", [(0, 1), (-1, 1), (1, 0), (12, float("nan")), (float("inf"), 1)]
)
def test_bad_animation_timing(fps, duration):
    config = RenderConfig(fps=fps, duration=duration)
    with pytest.raises(ValueError, match="positive"):
        next(writer.iter_animation_frames(sources(1), config))


def moving_square(fps, count, transparent=False):
    def images(*args):
        for i in range(count):
            frame = Image.new("RGBA", (48, 32), (3, 4, 5, 0))
            frame.paste((245, 10, 40, 255), (2 + i * 4, 2, 5 + i * 4, 7))
            yield frame

    config = RenderConfig(
        width=48, height=32, fps=fps, duration=count / fps, transparent=transparent
    )
    return images, config


def test_clear_moving_shape_in_transparent_gif(tmp_path, monkeypatch):
    out = tmp_path / "alpha.gif"
    frames, config = moving_square(30, 3, transparent=True)
    monkeypatch.setattr(writer, "iter_animation_frames", frames)
    writer.export_gif(sources(1), out, config)
    with Image.open(out) as result:
        assert result.n_frames == 3
        for index in range(3):
            result.seek(index)
            pixels = result.convert("RGBA")
            assert pixels.getpixel((0, 0))[3] == 0
            for j in range(3):
                assert pixels.getpixel((3 + j * 4, 4))[3] == (255 if j == index else 0)


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
@pytest.mark.parametrize(
    "fps,count,total", [(30, 2, 70), (24, 4, 170), (8, 2, 250), (12, 2, 170), (60, 4, 70)]
)
def test_last_frame_clock_for_encoded_gifs(tmp_path, monkeypatch, fps, count, total):
    out = tmp_path / "ffmpeg.gif"
    frames, config = moving_square(fps, count)
    monkeypatch.setattr(writer, "iter_animation_frames", frames)
    writer.export_gif(sources(1), out, config)
    with Image.open(out) as result:
        assert result.n_frames == count
        elapsed = 0
        for index in range(count):
            result.seek(index)
            elapsed += result.info["duration"]
            assert abs(elapsed - 1000 * (index + 1) / fps) <= 5.000001
        assert elapsed == total


def test_do_not_publish_incomplete_gif(tmp_path, monkeypatch):
    out = tmp_path / "approved.gif"
    out.write_bytes(b"approved")
    frames, config = moving_square(24, 2)
    config.duration = 3 / 24
    monkeypatch.setattr(writer, "iter_animation_frames", frames)
    with pytest.raises(ValueError, match="expected 3"):
        writer.export_gif(sources(1), out, config)
    assert out.read_bytes() == b"approved"


def test_uncovered_alpha_remains_unchanged_across_a_ribbon():
    import numpy as np

    from flowmap.renderer import _paint_mask

    height, width = 173, 761
    pixels = np.full((height, width, 4), (251, 42, 9, 5), dtype=np.uint8)
    mask = Image.new("L", (width, height))
    mask.putpixel((10, 2), 255)
    mask.putpixel((31, height - 1), 255)
    colors = np.full((width, 3), (27, 50, 81), dtype=np.float32)
    expected = pixels.copy()
    expected[2, 10] = expected[-1, 31] = [27, 50, 81, 255]
    _paint_mask(pixels, mask, colors)
    np.testing.assert_array_equal(pixels, expected)
