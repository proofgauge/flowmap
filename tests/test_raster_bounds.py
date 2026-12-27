import pytest
from PIL import ImageDraw

from flowmap.datasets import get_builtin_dataset, load_csv_text
from flowmap.models import RenderConfig
from flowmap.renderer import render_frame


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-Infinity", "1e500"])
def test_nonfinite_links_rejected_on_load(value):
    with pytest.raises(ValueError, match="finite"):
        load_csv_text(f"source,target,value\nA,B,{value}\n")


@pytest.mark.parametrize("supersample", [1, 2])
def test_focused_thin_nodes_use_integer_boxes(monkeypatch, supersample):
    original = ImageDraw.ImageDraw.rounded_rectangle
    boxes = []

    def capture(draw, xy, *args, **kwargs):
        boxes.append(xy)
        return original(draw, xy, *args, **kwargs)

    monkeypatch.setattr(ImageDraw.ImageDraw, "rounded_rectangle", capture)
    cfg = RenderConfig(
        width=641,
        height=361,
        theme="blueprint-tech",
        supersample=supersample,
        focus_node="Renewables",
    )
    image = render_frame(get_builtin_dataset("global-energy"), cfg, progress=1)
    assert image.size == (641, 361)
    assert boxes
    for x0, y0, x1, y1 in boxes:
        assert all(isinstance(v, int) for v in (x0, y0, x1, y1))
        assert x1 >= x0 and y1 >= y0
