# flowmap

Broadcast-grade **animated Sankey & alluvial flow diagram renderer** for YouTube documentaries, data explainers, and motion graphics — pure CPU Python (`Pillow` + `NumPy` + `FFmpeg`), zero GPU required.

![Animated Sankey Flow Reveal](docs/demo.gif)

## Proof Sheet — 4 Studio Themes & Focus Path Mode

![flowmap 4-theme proof sheet](docs/proof-sheet.png)

## Features

- **Multi-Stage Layout Engine**: Automatic DAG stage assignment (or explicit `stage` column), iterative barycenter crossing minimization, balanced vertical node heights, and port sorting to eliminate ribbon twists.
- **2x Supersampled Gradient Ribbons**: Smooth cubic Bézier ribbons with continuous source→target color gradients, rim edge highlights, progressive left-to-right draw-on reveal, and optional animated flow particles along each curve.
- **Zero-Overlap Typography**: Automatic per-stage vertical collision resolution with leader ticks and theme-matched frosted backing pills on intermediate stages.
- **Highlight-Single-Path Focus Mode**: Spotlight any node with `--focus <node>` to trace all upstream and downstream corridors while smoothly dimming unrelated flows.
- **4 Studio Themes**:
  - `editorial-cream` — archival documentary paper with serif masthead and print-ink ribbons
  - `midnight-data` — dark broadcast studio with luminous ribbons and glowing particle streams
  - `economist-clean` — crisp white financial-journalism styling with crimson masthead rule
  - `blueprint-tech` — engineering cyanotype grid with technical monospace labels
- **Built-in Documentary Datasets**: `national-budget`, `global-energy`, `silk-road`, plus custom CSV (`source,target,value,stage`) and structured JSON input.
- **Broadcast Export Formats**: Static **PNG**, palette-optimized animated **GIF**, H.264 **MP4**, and transparent-alpha VP9 **WebM** (`yuva420p`) ready for DaVinci Resolve, Premiere Pro, or CapCut.
- **Local Web UI (`flowmap studio`)**: Clean dark-mode HTTP studio with live CSV/JSON editor, dataset presets, theme switcher, focus-node spotlight, live preview, and one-click export.

## Installation

```bash
pip install -e .
```

Requires Python 3.11+ (`Pillow`, `numpy`). `ffmpeg` is used for MP4, transparent WebM, and palette-optimized GIF export.

## CLI Usage

```bash
# Render a built-in dataset to animated MP4
flowmap render global-energy -o energy.mp4 --theme midnight-data --width 1920 --height 1080 --fps 30 --duration 5.0

# Render transparent-alpha WebM overlay for video editing timelines
flowmap render national-budget -o budget_overlay.webm --theme editorial-cream

# Spotlight a single corridor with Focus Path Mode
flowmap render global-energy -o renewables_focus.png --theme blueprint-tech --focus Renewables

# Render from your own CSV (source,target,value,stage) or JSON file
flowmap render my_flows.csv -o output.gif --theme economist-clean --title "Trade Balance 2026"

# Launch the interactive local Web UI
flowmap studio --port 8765

# List built-in datasets and themes
flowmap datasets
flowmap themes
```

## Input Formats

### CSV
```csv
source,target,value,stage
Oil,Refining & Direct,184,0
Coal,Power Grid,108,0
Power Grid,Industry,62,1
Refining & Direct,Transport,128,1
```

### JSON
```json
{
  "title": "Global Primary Energy Flow",
  "subtitle": "Primary sources to end-use sectors (EJ)",
  "unit": "EJ",
  "stage_labels": ["PRIMARY SOURCES", "CONVERSION", "END-USE"],
  "links": [
    {"source": "Oil", "target": "Refining & Direct", "value": 184, "stage": 0},
    {"source": "Refining & Direct", "target": "Transport", "value": 128, "stage": 1}
  ]
}
```

## Python Library API

```python
from flowmap import RenderConfig, export_mp4, export_png, get_builtin_dataset

dataset = get_builtin_dataset("silk-road")
config = RenderConfig(
    width=1920,
    height=1080,
    theme="editorial-cream",
    particles=True,
    focus_node="Samarkand",
)

export_png(dataset, "silk_road.png", config)
export_mp4(dataset, "silk_road.mp4", config)
```

## License

MIT License — Copyright (c) 2026 proofgauge.

## Replacing an existing export

For flow map stills and animations, choose a regular file in a writable directory with enough room for a new copy. The exporter prepares the replacement beside the destination. It only replaces the previous file after a successful write and a nonempty result. Symlinks and directory destinations are rejected for these file outputs. A nonempty file can still contain invalid media.

For the Pillow animation path, delays now use rounded cumulative GIF clock ticks (10 ms). A one-second 30 fps animation gets 1000 ms of encoded delays instead of 900 ms. Use a positive rate up to 100 fps. Players can still apply their own minimum delays.

Covered entry points include `export_png`, `export_gif`, `export_mp4`, `export_webm`. Run `python -m pytest -q tests/test_output_commit.py` to exercise interrupted and successful writes.

## Interrupted exports

MP4 and WebM writers check frame dimensions and counts before publishing the output. A rendering exception or keyboard interrupt stops the encoder and leaves any existing export in place. Diagnostics go to a temporary file while frames are sent, so a full error pipe cannot block the render. Only the final 2 KiB are included in encoder errors. Allow space on the temporary volume for logs.

## Rendering small details

Node caps and labels snap to integer pixels after layout, including at odd resolutions and 2× supersampling. CSV and JSON flows require finite, positive values. Missing or infinite measurements must be resolved before rendering.

### Fitting many rows

A flow must move forward. To show a return trip, give the returning node a
new name, such as `Warehouse (return)`. A directed cycle now reports an
error. Repeated links get separate bands even when they refer to the same
Python object. Rows in one column share the available height. When standard
labels exceed that height, the renderer tries a single line with the
requested values and percentages. If the compact labels cannot fit at
8 pixels, increase the dimensions, shorten names or use `--no-values`
or `--no-percentages`. Inspect long names at the intended viewing size.

This example places 48 sources on a 1280 × 720 canvas.

```python
from flowmap.datasets import load_csv_text
from flowmap.export import export_png
from flowmap.models import RenderConfig

rows = "".join(f"S{i:02},Total,1\n" for i in range(48))
data = load_csv_text("source,target,value\n" + rows, title="Flow from 48 sources")
export_png(data, "flows.png", RenderConfig(width=1280, height=720, particles=False))
```

CSV files can have a UTF-8 byte order mark. Use unique, nonempty headers
and quote fields that contain commas. Write plain numbers such as `1000`
for amounts. The link CSV round trip retains optional color fields.
Keep JSON for dataset metadata.

File loaders retain the input path. The four exporters refuse that file
and its aliases, including hard links. For example, `new/../original.png`
cannot replace an input named `original.png` even if `new` does not exist yet.
Directory symlinks follow their real parent. The exporter checks again before
replacement. For in-memory data, choose a
different output yourself. Proof sheets also use a temporary file before
replacement. Avoid renaming inputs or sharing a destination during export.

### GIF and transparent output

The opaque FFmpeg path writes frames to a temporary PNG sequence as they
arrive. Allow room for all of those files. FFmpeg uses a final frame delay
computed from the clip duration. Without FFmpeg or when transparency is
requested, the Pillow path keeps indexed frames in memory. Both paths
validate the frame count and dimensions. Use rates up to 100 fps.

GIF transparency is binary. Pixels below 128 alpha become transparent and
the remaining pixels are solid. Transparent frames clear before the next
one is drawn. Use PNG or VP9 WebM for partial opacity. Ribbon blending now
leaves uncovered pixels unchanged. This can remove small rounding losses on
transparent artwork where the bounding rectangles of two ribbons overlap.

Run `python -m pytest -q tests/test_dense_delivery.py` with FFmpeg installed
to check dense layouts, input protection, transparency and timing.

### Encoder time limit

The streaming FFmpeg writer allows 300 seconds for each frame write and
another 300 seconds for the final flush and encoder exit. Rendering time
between writes does not consume this allowance. If the encoder stops reading
or fails to exit in time, the writer stops it and preserves the previous
output. The error identifies the frame or finalization step.

Set `FLOWMAP_ENCODER_TIMEOUT` to a positive number of seconds up to 86400
before starting the process to change this limit. Slow storage and long
finalization steps may need a larger allowance. This setting applies to
the streaming writer only.

### Small screens

At widths up to 800 pixels, use the Settings and Preview links to switch between the editor and preview on one scrolling page. Resizing the page leaves the export dimensions unchanged.

To check the layout locally, start `flowmap studio` on the loopback address.
With Node.js, Playwright and Chromium installed, run the command below in a
second terminal. Set `STUDIO_URL` to the local URL printed by Studio.
The test checks the actual page at eight widths from 320 to 1280 pixels.
Playwright is only needed for this test.

```sh
node tests/check-studio.cjs "$STUDIO_URL"
```
