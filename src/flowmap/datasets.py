"""Built-in documentary datasets and CSV/JSON loaders for flowmap."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path

from flowmap.models import FlowDataset, FlowLink


def _national_budget() -> FlowDataset:
    links = [
        # Stage 0 -> Stage 1 (Revenue Sources -> Treasury Pool)
        FlowLink("Income Tax", "General Fund", 2.42, stage=0),
        FlowLink("Corporate Tax", "General Fund", 0.53, stage=0),
        FlowLink("Customs & Excise", "General Fund", 0.31, stage=0),
        FlowLink("Borrowing (Deficit)", "General Fund", 1.83, stage=0),
        FlowLink("Payroll Tax", "Trust Funds", 1.71, stage=0),
        FlowLink("Payroll Tax", "General Fund", 0.08, stage=0),
        # Stage 1 -> Stage 2 (Treasury Pool -> Expenditures)
        FlowLink("Trust Funds", "Social Security", 1.46, stage=1),
        FlowLink("Trust Funds", "Healthcare", 0.25, stage=1),
        FlowLink("General Fund", "Healthcare", 1.44, stage=1),
        FlowLink("General Fund", "Defense", 0.91, stage=1),
        FlowLink("General Fund", "Net Interest", 0.89, stage=1),
        FlowLink("General Fund", "Income Security", 0.72, stage=1),
        FlowLink("General Fund", "Education & Infra", 0.64, stage=1),
        FlowLink("General Fund", "Other Agencies", 0.57, stage=1),
    ]
    return FlowDataset(
        title="Federal Fiscal Flow — FY2026",
        subtitle="Revenue collection through treasury funds into major outlay categories (USD Trillions)",
        source_note="Illustrative fiscal model based on CBO / OMB baseline structure",
        unit="T",
        unit_prefix="$",
        stage_labels=["REVENUE SOURCES", "TREASURY POOL", "EXPENDITURES"],
        links=links,
    )


def _global_energy() -> FlowDataset:
    links = [
        # Stage 0 -> Stage 1 (Primary Energy -> Conversion)
        FlowLink("Oil", "Refining & Direct", 184, stage=0),
        FlowLink("Oil", "Power Grid", 12, stage=0),
        FlowLink("Coal", "Power Grid", 108, stage=0),
        FlowLink("Coal", "Industry Direct", 56, stage=0),
        FlowLink("Natural Gas", "Power Grid", 68, stage=0),
        FlowLink("Natural Gas", "Refining & Direct", 76, stage=0),
        FlowLink("Renewables", "Power Grid", 54, stage=0),
        FlowLink("Renewables", "Refining & Direct", 34, stage=0),
        FlowLink("Nuclear", "Power Grid", 28, stage=0),
        # Stage 1 -> Stage 2 (Conversion -> End-Use Sectors)
        FlowLink("Power Grid", "Industry", 62, stage=1),
        FlowLink("Power Grid", "Buildings", 74, stage=1),
        FlowLink("Power Grid", "Transport", 8, stage=1),
        FlowLink("Power Grid", "Conversion Losses", 126, stage=1),
        FlowLink("Refining & Direct", "Transport", 128, stage=1),
        FlowLink("Refining & Direct", "Industry", 88, stage=1),
        FlowLink("Refining & Direct", "Buildings", 78, stage=1),
        FlowLink("Industry Direct", "Industry", 56, stage=1),
        # Stage 2 -> Stage 3 (End-Use Sectors -> Outcome)
        FlowLink("Industry", "Useful Energy", 142, stage=2),
        FlowLink("Industry", "Waste Heat", 64, stage=2),
        FlowLink("Transport", "Useful Energy", 42, stage=2),
        FlowLink("Transport", "Waste Heat", 94, stage=2),
        FlowLink("Buildings", "Useful Energy", 108, stage=2),
        FlowLink("Buildings", "Waste Heat", 44, stage=2),
        FlowLink("Conversion Losses", "Waste Heat", 126, stage=2),
    ]
    return FlowDataset(
        title="Global Primary Energy Flow",
        subtitle="From primary extraction through conversion to useful work and thermal losses (Exajoules)",
        source_note="Synthesized from IEA World Energy Balances (EJ)",
        unit="EJ",
        unit_prefix="",
        stage_labels=["PRIMARY SOURCES", "CONVERSION", "END-USE SECTORS", "OUTCOME"],
        links=links,
    )


def _silk_road() -> FlowDataset:
    links = [
        # Stage 0 -> Stage 1 (Origin -> Overland & Maritime Hubs)
        FlowLink("Han China", "Dunhuang", 42, stage=0),
        FlowLink("Han China", "Samarkand", 18, stage=0),
        FlowLink("Kushan India", "Samarkand", 24, stage=0),
        FlowLink("Kushan India", "Barygaza Port", 32, stage=0),
        FlowLink("Sogdiana", "Samarkand", 22, stage=0),
        FlowLink("Persia", "Ctesiphon", 34, stage=0),
        # Stage 1 -> Stage 2 (Hubs -> Commodities)
        FlowLink("Dunhuang", "Silk & Textiles", 30, stage=1),
        FlowLink("Dunhuang", "Paper & Lacquer", 12, stage=1),
        FlowLink("Samarkand", "Silk & Textiles", 28, stage=1),
        FlowLink("Samarkand", "Horses & Jade", 20, stage=1),
        FlowLink("Samarkand", "Spices & Gems", 16, stage=1),
        FlowLink("Barygaza Port", "Spices & Gems", 24, stage=1),
        FlowLink("Barygaza Port", "Silk & Textiles", 8, stage=1),
        FlowLink("Ctesiphon", "Glass & Metals", 22, stage=1),
        FlowLink("Ctesiphon", "Spices & Gems", 12, stage=1),
        # Stage 2 -> Stage 3 (Commodities -> Destination Markets)
        FlowLink("Silk & Textiles", "Roman Mediterranean", 44, stage=2),
        FlowLink("Silk & Textiles", "Parthian Cities", 22, stage=2),
        FlowLink("Spices & Gems", "Roman Mediterranean", 34, stage=2),
        FlowLink("Spices & Gems", "Levant Ports", 18, stage=2),
        FlowLink("Glass & Metals", "Parthian Cities", 14, stage=2),
        FlowLink("Glass & Metals", "Levant Ports", 8, stage=2),
        FlowLink("Horses & Jade", "Parthian Cities", 20, stage=2),
        FlowLink("Paper & Lacquer", "Levant Ports", 12, stage=2),
    ]
    return FlowDataset(
        title="Silk Road Trade Corridors — c. 200 CE",
        subtitle="Estimated caravan and maritime commodity volume across Eurasian hubs (Trade Index)",
        source_note="Historical reconstruction model for documentary visualization",
        unit="idx",
        unit_prefix="",
        stage_labels=["ORIGINS", "TRADE HUBS", "COMMODITIES", "MARKETS"],
        links=links,
    )


_BUILTIN_DATASETS = {
    "national-budget": _national_budget,
    "global-energy": _global_energy,
    "silk-road": _silk_road,
}

DATASET_NAMES: tuple[str, ...] = tuple(_BUILTIN_DATASETS.keys())


def get_builtin_dataset(name: str) -> FlowDataset:
    """Return one of the built-in curated datasets by name."""
    key = name.strip().lower()
    if key not in _BUILTIN_DATASETS:
        available = ", ".join(DATASET_NAMES)
        raise ValueError(f"Unknown dataset {name!r}. Available datasets: {available}")
    return _BUILTIN_DATASETS[key]()


def load_csv_text(
    text: str,
    *,
    title: str = "Flow Diagram",
    subtitle: str = "",
    unit: str = "",
    unit_prefix: str = "",
    source_note: str = "",
) -> FlowDataset:
    """Parse CSV text with columns: source,target,value[,stage[,color]]."""
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff").strip()))
    if reader.fieldnames is None:
        raise ValueError("CSV input is empty or missing a header row.")

    field_map = {f.strip().lower(): f for f in reader.fieldnames if f and f.strip()}
    if len(field_map) != len(reader.fieldnames):
        raise ValueError("CSV column names must be present and unique")
    for required in ("source", "target", "value"):
        if required not in field_map:
            raise ValueError(f"CSV missing required column {required!r}. Found: {reader.fieldnames}")

    links: list[FlowLink] = []
    for row in reader:
        if None in row:
            raise ValueError(f"Unexpected extra CSV fields at line {reader.line_num}")
        src = (row.get(field_map["source"]) or "").strip()
        tgt = (row.get(field_map["target"]) or "").strip()
        val_raw = (row.get(field_map["value"]) or "").strip()
        if not src and not tgt and not val_raw:
            continue
        stage: int | None = None
        if "stage" in field_map:
            st_raw = (row.get(field_map["stage"]) or "").strip()
            if st_raw != "":
                stage = int(st_raw)
        color: str | None = None
        if "color" in field_map:
            c_raw = (row.get(field_map["color"]) or "").strip()
            if c_raw:
                color = c_raw
        links.append(FlowLink(source=src, target=tgt, value=float(val_raw), stage=stage, color=color))

    if not links:
        raise ValueError("CSV contained no valid flow rows.")
    return FlowDataset(
        title=title,
        subtitle=subtitle,
        source_note=source_note,
        unit=unit,
        unit_prefix=unit_prefix,
        links=links,
    )


def load_csv_file(path: str | Path, **kwargs: str) -> FlowDataset:
    """Load a FlowDataset from a CSV file on disk."""
    p = Path(path)
    title = kwargs.pop("title", p.stem.replace("-", " ").replace("_", " ").title())
    dataset = load_csv_text(p.read_text(encoding="utf-8-sig"), title=title, **kwargs)
    dataset.input_path = str(p.absolute())
    return dataset


def _stage_index(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, (float, int, str)):
        raise ValueError("Expected an integer stage number")
    if isinstance(value, float) and not value.is_integer():
        raise ValueError("Expected an integer stage number")
    return int(value)


def load_json_text(text: str) -> FlowDataset:
    """Parse structured JSON into a FlowDataset."""
    data = json.loads(text.lstrip("\ufeff"))
    if not isinstance(data, dict):
        raise ValueError("JSON dataset must be an object with a 'links' list.")
    raw_links = data.get("links")
    if not isinstance(raw_links, list) or not raw_links:
        raise ValueError("JSON dataset must contain a non-empty 'links' array.")

    links: list[FlowLink] = []
    if not isinstance(data.get("stage_labels", []), list):
        raise ValueError("stage_labels must be a list")
    for field in ("node_colors", "node_stages"):
        if not isinstance(data.get(field, {}), dict):
            raise ValueError(f"{field} must be an object")
    for item in raw_links:
        if not isinstance(item, dict):
            raise ValueError("Each link in JSON must be an object.")
        if any(item.get(key) is None for key in ("source", "target", "value")):
            raise ValueError("Each link needs a source, target and value")
        if isinstance(item["value"], (bool, dict, list)):
            raise ValueError("Expected a numeric flow value")
        stage = item.get("stage")
        if any(isinstance(item[key], (list, dict, bool)) for key in ("source", "target")):
            raise ValueError("Expected a node name or a numeric identifier")
        links.append(
            FlowLink(
                source=str(item["source"]),
                target=str(item["target"]),
                value=float(item["value"]),
                stage=_stage_index(stage) if stage is not None else None,
                color=str(item["color"]) if item.get("color") else None,
            )
        )

    return FlowDataset(
        title=str(data.get("title", "Flow Diagram")),
        subtitle=str(data.get("subtitle", "")),
        source_note=str(data.get("source_note", "")),
        unit=str(data.get("unit", "")),
        unit_prefix=str(data.get("unit_prefix", "")),
        stage_labels=[str(s) for s in data.get("stage_labels", [])],
        node_colors={str(k): str(v) for k, v in data.get("node_colors", {}).items()},
        node_stages={str(k): _stage_index(v) for k, v in data.get("node_stages", {}).items()},
        links=links,
    )


def load_json_file(path: str | Path) -> FlowDataset:
    """Load a FlowDataset from a JSON file on disk."""
    dataset = load_json_text(Path(path).read_text(encoding="utf-8-sig"))
    dataset.input_path = str(Path(path).absolute())
    return dataset


def load_dataset(source: str | Path) -> FlowDataset:
    """Load either a built-in dataset name or a .csv / .json file path."""
    s = str(source).strip()
    if s.lower() in _BUILTIN_DATASETS:
        return get_builtin_dataset(s)
    p = Path(s)
    if not p.exists():
        available = ", ".join(DATASET_NAMES)
        raise FileNotFoundError(
            f"Dataset {s!r} not found as a file or built-in name (built-ins: {available})."
        )
    if p.suffix.lower() == ".json":
        return load_json_file(p)
    return load_csv_file(p)


def dataset_to_csv(dataset: FlowDataset) -> str:
    """Serialize a FlowDataset's links back to CSV text."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    include_color = any(link.color for link in dataset.links)
    writer.writerow(["source", "target", "value", "stage"] + (["color"] if include_color else []))
    for link in dataset.links:
        writer.writerow([
            link.source,
            link.target,
            link.value,
            "" if link.stage is None else link.stage,
            *([link.color or ""] if include_color else []),
        ])
    return buf.getvalue()
