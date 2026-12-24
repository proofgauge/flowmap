"""Multi-stage Sankey layout engine: staging, crossing minimization, and vertical balancing."""

from __future__ import annotations

from collections import defaultdict

from flowmap.models import FlowDataset, FlowLink, FlowNode, RibbonGeometry, SankeyLayout
from flowmap.themes import RGB, Theme, hex_to_rgb


def _assign_stages(dataset: FlowDataset) -> dict[str, int]:
    """Assign each node to an integer stage (0..S-1) respecting explicit stages and DAG topology."""
    nodes: list[str] = []
    seen: set[str] = set()
    outgoing: dict[str, list[FlowLink]] = defaultdict(list)
    incoming: dict[str, list[FlowLink]] = defaultdict(list)

    for link in dataset.links:
        for name in (link.source, link.target):
            if name not in seen:
                seen.add(name)
                nodes.append(name)
        outgoing[link.source].append(link)
        incoming[link.target].append(link)

    stage: dict[str, int] = dict(dataset.node_stages)

    # Respect explicit link.stage hints where provided
    for link in dataset.links:
        if link.stage is not None:
            stage.setdefault(link.source, link.stage)
            if link.target not in stage:
                stage[link.target] = link.stage + 1
            elif stage[link.target] <= stage[link.source]:
                stage[link.target] = stage[link.source] + 1

    # Seed any remaining root nodes (no incoming links) at stage 0
    for name in nodes:
        if name not in stage and not incoming[name]:
            stage[name] = 0

    # Longest-path relaxation for DAG ordering (bounded iterations to guard against accidental cycles)
    max_iters = max(len(nodes) * 2, 16)
    for _ in range(max_iters):
        changed = False
        for link in dataset.links:
            s_src = stage.get(link.source, 0)
            s_tgt = stage.get(link.target)
            if s_tgt is None or s_tgt <= s_src:
                stage[link.target] = s_src + 1
                changed = True
            if link.source not in stage:
                stage[link.source] = s_src
                changed = True
        if not changed:
            break

    # Normalize stages to dense 0..S-1
    unique_stages = sorted(set(stage.values()))
    remap = {old: idx for idx, old in enumerate(unique_stages)}
    stage = {n: remap[s] for n, s in stage.items()}

    # Push pure sink nodes (no outgoing links) to the rightmost stage if they weren't explicitly pinned
    max_stage = max(stage.values()) if stage else 0
    explicit_nodes = set(dataset.node_stages.keys())
    for link in dataset.links:
        if link.stage is not None:
            explicit_nodes.add(link.source)
    for name in nodes:
        if not outgoing[name] and name not in explicit_nodes and stage[name] < max_stage:
            stage[name] = max_stage

    return stage


def _minimize_crossings(
    stages: list[list[str]],
    links: list[FlowLink],
    node_values: dict[str, float],
    sweeps: int = 8,
) -> list[list[str]]:
    """Order nodes within each stage using weighted barycenter sweeps to minimize ribbon crossings."""
    adj_in: dict[str, list[tuple[str, float]]] = defaultdict(list)
    adj_out: dict[str, list[tuple[str, float]]] = defaultdict(list)
    for link in links:
        adj_out[link.source].append((link.target, link.value))
        adj_in[link.target].append((link.source, link.value))

    # Initial order: largest flow first within each stage for visual stability
    ordered = [sorted(col, key=lambda n: (-node_values[n], n)) for col in stages]

    def pos_map() -> dict[str, float]:
        pm: dict[str, float] = {}
        for col in ordered:
            denom = max(len(col) - 1, 1)
            for idx, name in enumerate(col):
                pm[name] = idx / denom
        return pm

    for _ in range(sweeps):
        # Forward sweep (left to right)
        pm = pos_map()
        for s in range(1, len(ordered)):
            def _bary_in(name: str, _pm: dict[str, float] = pm) -> tuple[float, float]:
                nbrs = adj_in[name]
                if not nbrs:
                    return (_pm[name], -node_values[name])
                w_sum = sum(w for _, w in nbrs)
                avg = sum(_pm[u] * w for u, w in nbrs) / w_sum
                return (avg, -node_values[name])

            ordered[s].sort(key=_bary_in)

        # Backward sweep (right to left)
        pm = pos_map()
        for s in range(len(ordered) - 2, -1, -1):
            def _bary_out(name: str, _pm: dict[str, float] = pm) -> tuple[float, float]:
                nbrs = adj_out[name]
                if not nbrs:
                    return (_pm[name], -node_values[name])
                w_sum = sum(w for _, w in nbrs)
                avg = sum(_pm[v] * w for v, w in nbrs) / w_sum
                return (avg, -node_values[name])

            ordered[s].sort(key=_bary_out)

    return ordered


def _resolve_stage_overlaps(
    nodes_in_stage: list[FlowNode],
    plot_top: float,
    plot_bottom: float,
    gap: float,
) -> None:
    """Push nodes apart within a stage so they never overlap and stay inside [plot_top, plot_bottom]."""
    if not nodes_in_stage:
        return
    # Top-down pass
    y = max(plot_top, nodes_in_stage[0].y)
    nodes_in_stage[0].y = y
    for i in range(1, len(nodes_in_stage)):
        prev = nodes_in_stage[i - 1]
        min_y = prev.y + prev.height + gap
        if nodes_in_stage[i].y < min_y:
            nodes_in_stage[i].y = min_y

    # Bottom-up pass if pushed past plot_bottom
    last = nodes_in_stage[-1]
    overflow = (last.y + last.height) - plot_bottom
    if overflow > 0:
        last.y -= overflow
        for i in range(len(nodes_in_stage) - 2, -1, -1):
            nxt = nodes_in_stage[i + 1]
            max_y = nxt.y - gap - nodes_in_stage[i].height
            if nodes_in_stage[i].y > max_y:
                nodes_in_stage[i].y = max_y

    # Clamp top just in case
    if nodes_in_stage[0].y < plot_top:
        shift = plot_top - nodes_in_stage[0].y
        for n in nodes_in_stage:
            n.y += shift


def compute_layout(
    dataset: FlowDataset,
    theme: Theme,
    width: int = 1600,
    height: int = 900,
) -> SankeyLayout:
    """Compute a balanced, crossing-minimized multi-stage Sankey layout."""
    stage_of = _assign_stages(dataset)
    num_stages = max(stage_of.values()) + 1

    in_sum: dict[str, float] = defaultdict(float)
    out_sum: dict[str, float] = defaultdict(float)
    for link in dataset.links:
        out_sum[link.source] += link.value
        in_sum[link.target] += link.value

    node_values: dict[str, float] = {
        name: max(in_sum[name], out_sum[name]) for name in stage_of
    }

    raw_stages: list[list[str]] = [[] for _ in range(num_stages)]
    for name, st in stage_of.items():
        raw_stages[st].append(name)

    ordered_stages = _minimize_crossings(raw_stages, dataset.links, node_values)

    # Compute total flow as the max stage sum (usually stage 0 sum)
    stage_totals = [sum(node_values[n] for n in col) for col in ordered_stages]
    total_flow = max(stage_totals) if stage_totals else 1.0

    # Generous broadcast margins for title, headers, left/right outer labels, and source note
    plot_left = width * 0.165
    plot_right = width * 0.825
    plot_top = height * 0.175
    plot_bottom = height * 0.915
    plot_h = plot_bottom - plot_top
    plot_w = plot_right - plot_left

    node_w = max(12.0, min(20.0, width * 0.0115))
    max_nodes_in_col = max((len(col) for col in ordered_stages), default=1)
    node_gap = max(10.0, min(24.0, plot_h / max(max_nodes_in_col * 4.2, 10.0)))

    # Uniform vertical scale so the busiest stage fits cleanly with node_gap padding
    scales: list[float] = []
    for col in ordered_stages:
        if not col:
            continue
        col_sum = sum(node_values[n] for n in col)
        avail = plot_h - node_gap * max(len(col) - 1, 0)
        if col_sum > 0 and avail > 0:
            scales.append(avail / col_sum)
    px_per_unit = min(scales) * 0.94 if scales else 1.0

    # Assign crisp palette colors
    palette = theme.palette
    node_color_map: dict[str, RGB] = {}
    color_idx = 0
    for s_idx, col in enumerate(ordered_stages):
        # Offset each stage's starting color slightly so adjacent stages show vibrant gradients
        stage_offset = (s_idx * 3) % len(palette)
        for idx, name in enumerate(col):
            if name in dataset.node_colors:
                node_color_map[name] = hex_to_rgb(dataset.node_colors[name])
            else:
                node_color_map[name] = palette[(stage_offset + idx) % len(palette)]
                color_idx += 1

    # Stage X coordinates
    if num_stages == 1:
        stage_xs = [plot_left + (plot_w - node_w) * 0.5]
    else:
        usable_w = plot_w - node_w
        stage_xs = [plot_left + usable_w * (i / (num_stages - 1)) for i in range(num_stages)]

    # Build FlowNode objects with vertically centered initial placement
    nodes: dict[str, FlowNode] = {}
    stage_nodes: list[list[FlowNode]] = []
    min_node_h = max(8.0, height * 0.011)

    for s_idx, col in enumerate(ordered_stages):
        heights = [max(min_node_h, node_values[n] * px_per_unit) for n in col]
        total_h = sum(heights) + node_gap * max(len(col) - 1, 0)
        # Rescale down gently if min_node_h pushed total_h slightly past plot_h
        if total_h > plot_h and sum(heights) > 0:
            shrink = (plot_h - node_gap * max(len(col) - 1, 0)) / sum(heights)
            heights = [max(5.0, h * shrink) for h in heights]
            total_h = sum(heights) + node_gap * max(len(col) - 1, 0)

        y_cursor = plot_top + max(0.0, (plot_h - total_h) * 0.5)
        col_nodes: list[FlowNode] = []
        for idx, (name, h) in enumerate(zip(col, heights, strict=True)):
            fn = FlowNode(
                name=name,
                stage=s_idx,
                value=node_values[name],
                share=(node_values[name] / total_flow) if total_flow > 0 else 0.0,
                x=stage_xs[s_idx],
                y=y_cursor,
                width=node_w,
                height=h,
                color=node_color_map[name],
                order=idx,
            )
            nodes[name] = fn
            col_nodes.append(fn)
            y_cursor += h + node_gap
        stage_nodes.append(col_nodes)

    # Light vertical relaxation so ribbons sit naturally horizontal
    adj_in_links: dict[str, list[FlowLink]] = defaultdict(list)
    adj_out_links: dict[str, list[FlowLink]] = defaultdict(list)
    for link in dataset.links:
        adj_out_links[link.source].append(link)
        adj_in_links[link.target].append(link)

    for _ in range(4):
        for s_idx in range(num_stages):
            for fn in stage_nodes[s_idx]:
                weighted_y = 0.0
                weight_total = 0.0
                for lk in adj_in_links[fn.name]:
                    weighted_y += nodes[lk.source].y_center * lk.value
                    weight_total += lk.value
                for lk in adj_out_links[fn.name]:
                    weighted_y += nodes[lk.target].y_center * lk.value
                    weight_total += lk.value
                if weight_total > 0:
                    target_center = weighted_y / weight_total
                    target_y = target_center - fn.height * 0.5
                    fn.y = fn.y * 0.65 + target_y * 0.35
            _resolve_stage_overlaps(stage_nodes[s_idx], plot_top, plot_bottom, node_gap)

    # Compute exact ribbon port Y offsets sorted by opposite node Y to eliminate edge twists
    out_ports: dict[int, tuple[float, float]] = {}
    in_ports: dict[int, tuple[float, float]] = {}
    link_index = {id(lk): i for i, lk in enumerate(dataset.links)}

    for fn in nodes.values():
        outs = adj_out_links[fn.name]
        if outs:
            outs_sorted = sorted(
                outs,
                key=lambda lk: (nodes[lk.target].y_center, nodes[lk.target].stage),
            )
            total_out = sum(lk.value for lk in outs_sorted)
            scale = fn.height / total_out if total_out > 0 else 0.0
            y_cur = fn.y
            for lk in outs_sorted:
                h = lk.value * scale
                out_ports[link_index[id(lk)]] = (y_cur, y_cur + h)
                y_cur += h

        ins = adj_in_links[fn.name]
        if ins:
            ins_sorted = sorted(
                ins,
                key=lambda lk: (nodes[lk.source].y_center, -nodes[lk.source].stage),
            )
            total_in = sum(lk.value for lk in ins_sorted)
            scale = fn.height / total_in if total_in > 0 else 0.0
            y_cur = fn.y
            for lk in ins_sorted:
                h = lk.value * scale
                in_ports[link_index[id(lk)]] = (y_cur, y_cur + h)
                y_cur += h

    ribbons: list[RibbonGeometry] = []
    for idx, lk in enumerate(dataset.links):
        src = nodes[lk.source]
        tgt = nodes[lk.target]
        y0_top, y0_bot = out_ports[idx]
        y1_top, y1_bot = in_ports[idx]
        src_col = hex_to_rgb(lk.color) if lk.color else src.color
        tgt_col = hex_to_rgb(lk.color) if lk.color else tgt.color
        ribbons.append(
            RibbonGeometry(
                link=lk,
                source_node=src,
                target_node=tgt,
                x0=src.x + src.width,
                y0_top=y0_top,
                y0_bot=y0_bot,
                x1=tgt.x,
                y1_top=y1_top,
                y1_bot=y1_bot,
                source_color=src_col,
                target_color=tgt_col,
                stage_span_index=src.stage,
            )
        )

    # Sort ribbons so thinner ribbons render on top of thicker ribbons (better visual depth)
    ribbons.sort(key=lambda r: -r.link.value)

    # Stage headers
    stage_labels = list(dataset.stage_labels)
    while len(stage_labels) < num_stages:
        stage_labels.append(f"STAGE {len(stage_labels) + 1}")
    stage_labels = stage_labels[:num_stages]

    return SankeyLayout(
        dataset=dataset,
        width=width,
        height=height,
        num_stages=num_stages,
        nodes=nodes,
        stages=stage_nodes,
        ribbons=ribbons,
        plot_left=plot_left,
        plot_right=plot_right,
        plot_top=plot_top,
        plot_bottom=plot_bottom,
        total_flow=total_flow,
        stage_labels=stage_labels,
    )


def find_focus_subgraph(
    layout: SankeyLayout,
    focus_node: str | None,
) -> tuple[set[str], set[int]]:
    """Return (focused_node_names, focused_ribbon_indices) tracing all upstream & downstream paths."""
    if not focus_node or not focus_node.strip():
        return (set(layout.nodes.keys()), set(range(len(layout.ribbons))))

    query = focus_node.strip().lower()
    matched = [n for n in layout.nodes if n.lower() == query]
    if not matched:
        matched = [n for n in layout.nodes if query in n.lower()]
    if not matched:
        return (set(layout.nodes.keys()), set(range(len(layout.ribbons))))

    seed = matched[0]
    out_adj: dict[str, list[tuple[str, int]]] = defaultdict(list)
    in_adj: dict[str, list[tuple[str, int]]] = defaultdict(list)
    for idx, r in enumerate(layout.ribbons):
        out_adj[r.source_node.name].append((r.target_node.name, idx))
        in_adj[r.target_node.name].append((r.source_node.name, idx))

    focused_nodes: set[str] = {seed}
    focused_ribbons: set[int] = set()

    # Traverse downstream
    stack = [seed]
    visited_down = {seed}
    while stack:
        cur = stack.pop()
        for nxt, r_idx in out_adj[cur]:
            focused_ribbons.add(r_idx)
            focused_nodes.add(nxt)
            if nxt not in visited_down:
                visited_down.add(nxt)
                stack.append(nxt)

    # Traverse upstream
    stack = [seed]
    visited_up = {seed}
    while stack:
        cur = stack.pop()
        for prev, r_idx in in_adj[cur]:
            focused_ribbons.add(r_idx)
            focused_nodes.add(prev)
            if prev not in visited_up:
                visited_up.add(prev)
                stack.append(prev)

    return focused_nodes, focused_ribbons
