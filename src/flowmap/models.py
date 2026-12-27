"""Core data structures for flowmap."""

from __future__ import annotations

from dataclasses import dataclass, field
from math import isfinite


@dataclass(slots=True)
class FlowLink:
    """A directed weighted flow between two nodes."""

    source: str
    target: str
    value: float
    stage: int | None = None
    color: str | None = None

    def __post_init__(self) -> None:
        self.source = self.source.strip()
        self.target = self.target.strip()
        if not self.source or not self.target:
            raise ValueError("FlowLink source and target must be non-empty strings.")
        if self.source == self.target:
            raise ValueError(f"Self-loop detected on node {self.source!r}.")
        self.value = float(self.value)
        if not isfinite(self.value) or self.value <= 0:
            raise ValueError(f"FlowLink value must be positive and finite, got {self.value}.")


@dataclass(slots=True)
class FlowDataset:
    """A complete Sankey / alluvial flow dataset."""

    title: str
    links: list[FlowLink]
    subtitle: str = ""
    source_note: str = ""
    unit: str = ""
    unit_prefix: str = ""
    stage_labels: list[str] = field(default_factory=list)
    node_colors: dict[str, str] = field(default_factory=dict)
    node_stages: dict[str, int] = field(default_factory=dict)
    input_path: str | None = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        if not self.links:
            raise ValueError("FlowDataset must contain at least one FlowLink.")

    def format_value(self, value: float) -> str:
        """Format a numeric flow value with prefix/unit cleanly."""
        if abs(value - round(value)) < 1e-6 and abs(value) >= 10:
            num = f"{int(round(value)):,}"
        elif abs(value) >= 100:
            num = f"{value:,.0f}"
        elif abs(value) >= 10:
            num = f"{value:,.1f}".rstrip("0").rstrip(".")
        else:
            num = f"{value:,.2f}".rstrip("0").rstrip(".")
        prefix = self.unit_prefix
        suffix = f" {self.unit}" if self.unit and not self.unit.startswith(("%", "T", "B", "M", "K")) else self.unit
        return f"{prefix}{num}{suffix}".strip()


@dataclass(slots=True)
class FlowNode:
    """Computed geometric layout for a node in the Sankey diagram."""

    name: str
    stage: int
    value: float
    share: float
    x: float
    y: float
    width: float
    height: float
    color: tuple[int, int, int]
    order: int = 0

    @property
    def y_center(self) -> float:
        return self.y + self.height * 0.5


@dataclass(slots=True)
class RibbonGeometry:
    """Computed geometric layout for a single ribbon between two nodes."""

    link: FlowLink
    source_node: FlowNode
    target_node: FlowNode
    x0: float
    y0_top: float
    y0_bot: float
    x1: float
    y1_top: float
    y1_bot: float
    source_color: tuple[int, int, int]
    target_color: tuple[int, int, int]
    stage_span_index: int  # 0-based index of the source stage for reveal timing


@dataclass(slots=True)
class SankeyLayout:
    """Full computed layout ready for rendering."""

    dataset: FlowDataset
    width: int
    height: int
    num_stages: int
    nodes: dict[str, FlowNode]
    stages: list[list[FlowNode]]
    ribbons: list[RibbonGeometry]
    plot_left: float
    plot_right: float
    plot_top: float
    plot_bottom: float
    total_flow: float
    stage_labels: list[str]


@dataclass(slots=True)
class RenderConfig:
    """Configuration controlling appearance and animation of a flowmap render."""

    width: int = 1600
    height: int = 900
    theme: str = "editorial-cream"
    supersample: int = 2
    show_values: bool = True
    show_percentages: bool = True
    show_stage_headers: bool = True
    particles: bool = True
    particle_density: float = 1.0
    focus_node: str | None = None
    transparent: bool = False
    ribbon_opacity: float | None = None
    fps: int = 30
    duration: float = 4.5
    reveal_fraction: float = 0.68
