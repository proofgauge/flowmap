"""Tests for built-in datasets and CSV/JSON loaders."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from flowmap.datasets import (
    DATASET_NAMES,
    dataset_to_csv,
    get_builtin_dataset,
    load_csv_file,
    load_csv_text,
    load_dataset,
    load_json_file,
    load_json_text,
)
from flowmap.models import FlowLink


def test_builtin_datasets_exist_and_valid() -> None:
    assert set(DATASET_NAMES) == {"national-budget", "global-energy", "silk-road"}
    for name in DATASET_NAMES:
        ds = get_builtin_dataset(name)
        assert ds.title
        assert len(ds.links) >= 10
        assert len(ds.stage_labels) >= 3


def test_unknown_builtin_raises() -> None:
    with pytest.raises(ValueError, match="Unknown dataset"):
        get_builtin_dataset("does-not-exist")


def test_load_csv_text_and_roundtrip() -> None:
    ds = get_builtin_dataset("national-budget")
    csv_text = dataset_to_csv(ds)
    parsed = load_csv_text(csv_text, title="Roundtrip", unit="T", unit_prefix="$")
    assert len(parsed.links) == len(ds.links)
    assert parsed.links[0].source == ds.links[0].source
    assert parsed.links[0].value == pytest.approx(ds.links[0].value)
    assert parsed.format_value(2.42) == "$2.42T"


def test_load_csv_without_stage_column() -> None:
    text = "source,target,value\nA,B,10\nB,C,10\n"
    ds = load_csv_text(text)
    assert len(ds.links) == 2
    assert ds.links[0].stage is None


def test_load_csv_missing_required_column() -> None:
    with pytest.raises(ValueError, match="missing required column"):
        load_csv_text("from,to,weight\nA,B,5\n")


def test_load_json_text_and_file(tmp_path: Path) -> None:
    payload = {
        "title": "Trade",
        "subtitle": "Sub",
        "unit": "B",
        "unit_prefix": "$",
        "stage_labels": ["ORIGIN", "DEST"],
        "node_colors": {"North": "#112233"},
        "links": [
            {"source": "North", "target": "South", "value": 45, "stage": 0},
            {"source": "East", "target": "South", "value": 25, "stage": 0},
        ],
    }
    raw = json.dumps(payload)
    ds = load_json_text(raw)
    assert ds.title == "Trade"
    assert ds.node_colors["North"] == "#112233"
    assert len(ds.links) == 2

    json_file = tmp_path / "flows.json"
    json_file.write_text(raw, encoding="utf-8")
    ds2 = load_json_file(json_file)
    assert len(ds2.links) == 2
    assert load_dataset(json_file).title == "Trade"


def test_load_csv_file(tmp_path: Path) -> None:
    csv_file = tmp_path / "my_energy.csv"
    csv_file.write_text("source,target,value\nSolar,Grid,50\nGrid,Homes,50\n", encoding="utf-8")
    ds = load_csv_file(csv_file)
    assert ds.title == "My Energy"
    assert len(ds.links) == 2


def test_flow_link_validation() -> None:
    with pytest.raises(ValueError, match="Self-loop"):
        FlowLink("A", "A", 10)
    with pytest.raises(ValueError, match="positive"):
        FlowLink("A", "B", 0)
    with pytest.raises(ValueError, match="non-empty"):
        FlowLink("", "B", 5)
