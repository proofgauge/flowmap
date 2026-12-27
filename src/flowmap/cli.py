"""Command-line interface for flowmap."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from flowmap._output import staged_output
from flowmap.datasets import DATASET_NAMES, get_builtin_dataset, load_dataset
from flowmap.export import export_gif, export_mp4, export_png, export_webm
from flowmap.models import RenderConfig
from flowmap.renderer import render_proof_sheet
from flowmap.studio import run_studio
from flowmap.themes import THEME_NAMES, THEMES


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="flowmap",
        description="Broadcast-grade animated Sankey & alluvial flow diagram renderer.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # render
    p_render = sub.add_parser("render", help="Render a Sankey diagram to PNG, GIF, MP4, or WebM.")
    p_render.add_argument(
        "source",
        help=f"Path to CSV/JSON file or built-in dataset name ({', '.join(DATASET_NAMES)}).",
    )
    p_render.add_argument("-o", "--output", required=True, help="Output file path (.png, .gif, .mp4, .webm).")
    p_render.add_argument("--theme", default="editorial-cream", choices=THEME_NAMES, help="Visual theme.")
    p_render.add_argument("--width", type=int, default=1600, help="Output width in pixels.")
    p_render.add_argument("--height", type=int, default=900, help="Output height in pixels.")
    p_render.add_argument("--fps", type=int, default=30, help="Frames per second for animated formats.")
    p_render.add_argument("--duration", type=float, default=4.5, help="Animation duration in seconds.")
    p_render.add_argument("--progress", type=float, default=1.0, help="Reveal progress (0.0-1.0) for static PNG.")
    p_render.add_argument("--focus", default=None, help="Highlight single flow path connected to this node.")
    p_render.add_argument("--title", default=None, help="Override diagram title.")
    p_render.add_argument("--subtitle", default=None, help="Override diagram subtitle.")
    p_render.add_argument("--no-particles", action="store_true", help="Disable animated flow particles.")
    p_render.add_argument("--no-values", action="store_true", help="Hide numeric flow values on labels.")
    p_render.add_argument("--no-percentages", action="store_true", help="Hide percentage shares on labels.")
    p_render.add_argument("--transparent", action="store_true", help="Render with transparent alpha background.")
    p_render.add_argument("--supersample", type=int, default=2, choices=(1, 2, 3), help="Supersampling factor.")

    # proof-sheet
    p_sheet = sub.add_parser("proof-sheet", help="Generate the 4-theme multi-panel proof sheet PNG.")
    p_sheet.add_argument("-o", "--output", default="docs/proof-sheet.png", help="Output PNG path.")
    p_sheet.add_argument("--width", type=int, default=2400, help="Proof sheet width.")
    p_sheet.add_argument("--height", type=int, default=1480, help="Proof sheet height.")

    # datasets
    sub.add_parser("datasets", help="List built-in documentary datasets.")

    # themes
    sub.add_parser("themes", help="List available visual themes.")

    # studio
    p_studio = sub.add_parser("studio", help="Launch the local dark-mode flowmap studio Web UI.")
    p_studio.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1).")
    p_studio.add_argument("--port", type=int, default=8765, help="Bind port (default: 8765).")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        return _run(args, parser)
    except (OSError, ValueError, RuntimeError, OverflowError) as exc:
        parser.error(str(exc))


def _run(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    if args.command == "datasets":
        for name in DATASET_NAMES:
            ds = get_builtin_dataset(name)
            print(f"{name:18s}  {ds.title} ({len(ds.links)} links)")
        return 0

    if args.command == "themes":
        for name in THEME_NAMES:
            t = THEMES[name]
            print(f"{name:18s}  {t.display_name} — {t.description}")
        return 0

    if args.command == "proof-sheet":
        out = Path(args.output)
        with staged_output(out) as staged:
            img = render_proof_sheet(width=args.width, height=args.height)
            img.save(staged, format="PNG", optimize=True)
        print(f"Saved proof sheet to {out} ({img.width}x{img.height})")
        return 0

    if args.command == "studio":
        run_studio(host=args.host, port=args.port)
        return 0

    if args.command == "render":
        ds = load_dataset(args.source)
        if args.title:
            ds.title = args.title
        if args.subtitle:
            ds.subtitle = args.subtitle

        out = Path(args.output)
        ext = out.suffix.lower()
        cfg = RenderConfig(
            width=args.width,
            height=args.height,
            theme=args.theme,
            supersample=args.supersample,
            show_values=not args.no_values,
            show_percentages=not args.no_percentages,
            particles=not args.no_particles,
            focus_node=args.focus,
            transparent=args.transparent or (ext == ".webm"),
            fps=args.fps,
            duration=args.duration,
        )

        if ext == ".png":
            export_png(ds, out, cfg, progress=args.progress)
        elif ext == ".gif":
            export_gif(ds, out, cfg)
        elif ext == ".mp4":
            export_mp4(ds, out, cfg)
        elif ext == ".webm":
            export_webm(ds, out, cfg)
        else:
            parser.error(f"Unsupported output extension {ext!r}. Use .png, .gif, .mp4, or .webm.")
        print(f"Rendered {out}")
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
