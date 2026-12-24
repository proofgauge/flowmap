"""Tests for the multi-stage Sankey layout engine."""

from __future__ import annotations

from flowmap.datasets import get_builtin_dataset, load_csv_text
from flowmap.layout import compute_layout, find_focus_subgraph
from flowmap.themes import get_theme


def test_automatic_stage_inference_without_stage_column() -> None:
    ds = load_csv_text(
        "source,target,value\n"
        "Coal,Grid,40\n"
        "Gas,Grid,60\n"
        "Grid,Industry,55\n"
        "Grid,Homes,45\n"
        "Industry,Output,55\n"
        "Homes,Output,45\n"
    )
    layout = compute_layout(ds, get_theme("editorial-cream"), width=1200, height=700)
    assert layout.num_stages == 4
    assert layout.nodes["Coal"].stage == 0
    assert layout.nodes["Grid"].stage == 1
    assert layout.nodes["Industry"].stage == 2
    assert layout.nodes["Output"].stage == 3


def test_nodes_do_not_overlap_within_any_stage() -> None:
    theme = get_theme("midnight-data")
    for name in ("national-budget", "global-energy", "silk-road"):
        ds = get_builtin_dataset(name)
        layout = compute_layout(ds, theme, width=1600, height=900)
        for col in layout.stages:
            ordered = sorted(col, key=lambda n: n.y)
            for a, b in zip(ordered, ordered[1:], strict=False):
                assert a.y + a.height <= b.y + 0.5, f"Overlap in {name}: {a.name} & {b.name}"
                assert a.y >= layout.plot_top - 5.0
                assert b.y + b.height <= layout.plot_bottom + 5.0


def test_crossing_minimization_orders_connected_nodes() -> None:
    ds = load_csv_text(
        "source,target,value\n"
        "A,X,80\n"
        "B,Y,30\n"
    )
    layout = compute_layout(ds, get_theme("economist-clean"), width=1000, height=600)
    assert layout.nodes["A"].y < layout.nodes["B"].y
    assert layout.nodes["X"].y < layout.nodes["Y"].y


def test_focus_subgraph_traces_upstream_and_downstream() -> None:
    ds = get_builtin_dataset("global-energy")
    layout = compute_layout(ds, get_theme("blueprint-tech"))
    focused_nodes, focused_ribbons = find_focus_subgraph(layout, "Renewables")
    assert "Renewables" in focused_nodes
    assert "Power Grid" in focused_nodes
    assert "Useful Energy" in focused_nodes
    assert "Coal" not in focused_nodes
    assert 0 < len(focused_ribbons) < len(layout.ribbons)


def test_focus_subgraph_unknown_node_falls_back_to_all() -> None:
    ds = get_builtin_dataset("national-budget")
    layout = compute_layout(ds, get_theme("editorial-cream"))
    nodes, ribbons = find_focus_subgraph(layout, "NonExistentNode")
    assert len(nodes) == len(layout.nodes)
    assert len(ribbons) == len(layout.ribbons)
