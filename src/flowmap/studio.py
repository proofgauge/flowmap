"""Clean dark-mode local Web UI (flowmap studio) for interactive Sankey design and export."""

from __future__ import annotations

import base64
import io
import json
import tempfile
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from flowmap.datasets import (
    DATASET_NAMES,
    dataset_to_csv,
    get_builtin_dataset,
    load_csv_text,
    load_json_text,
)
from flowmap.export import export_gif, export_mp4, export_png, export_webm
from flowmap.models import FlowDataset, RenderConfig
from flowmap.renderer import render_frame
from flowmap.themes import THEME_NAMES, THEMES

STUDIO_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>flowmap studio</title>
<style>
:root { color-scheme: dark; }
  :root {
    --bg: #0b0f19;
    --panel: #111827;
    --border: #1f2937;
    --text: #f3f4f6;
    --muted: #9ca3af;
    --accent: #22d3ee;
    --accent-hover: #06b6d4;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: var(--bg);
    color: var(--text);
    display: grid;
    grid-template-columns: 390px 1fr;
    height: 100vh;
    overflow: hidden;
  }
  aside {
    background: var(--panel);
    border-right: 1px solid var(--border);
    padding: 18px;
    display: flex;
    flex-direction: column;
    gap: 12px;
    overflow-y: auto;
  }
  header h1 {
    margin: 0;
    font-size: 18px;
    letter-spacing: 0.02em;
    display: flex;
    align-items: center;
    gap: 8px;
  }
  header span.badge {
    font-size: 11px;
    background: rgba(34,211,238,0.14);
    color: var(--accent);
    padding: 2px 7px;
    border-radius: 999px;
    font-weight: 600;
  }
  label {
    display: block;
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--muted);
    margin-bottom: 5px;
  }
  select, input[type="text"], input[type="number"], textarea {
    width: 100%;
    background: #0b1120;
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 8px 10px;
    font-size: 13px;
  }
  textarea {
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 12px;
    min-height: 210px;
    resize: vertical;
    line-height: 1.45;
  }
  .row { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
  .checks { display: flex; gap: 14px; font-size: 12px; color: var(--muted); align-items: center; }
  .checks label { display: flex; gap: 6px; align-items: center; text-transform: none; letter-spacing: 0; margin: 0; color: var(--text); cursor: pointer; }
  .btn-row { display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px; }
  button {
    background: #1f2937;
    color: var(--text);
    border: 1px solid #374151;
    border-radius: 6px;
    padding: 9px 12px;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
  }
  button.primary {
    background: var(--accent);
    color: #08101c;
    border-color: var(--accent);
  }
  button.primary:hover { background: var(--accent-hover); }
  button:hover { border-color: var(--accent); }
  main {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    padding: 24px;
    position: relative;
    overflow: hidden;
  }
  #preview {
    max-width: 100%;
    max-height: 86vh;
    border-radius: 8px;
    box-shadow: 0 24px 60px rgba(0,0,0,0.55);
    border: 1px solid var(--border);
    background: #050810;
  }
  #status {
    margin-top: 10px;
    font-size: 12px;
    color: var(--muted);
  }

  /* Keep both work areas reachable when a second column no longer fits. */
  .studio-nav { display: none; }
  #studio-editor, #studio-preview { min-width: 0; }
  #status { max-width: 100%; overflow-wrap: anywhere; }
  :focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
  @media (max-width: 800px) {
    html { scroll-padding-top: 52px; }
    body { display: block; height: auto; overflow: visible; }
    .studio-nav {
      display: flex;
      position: sticky;
      top: 0;
      z-index: 2;
      background: var(--bg);
      border-bottom: 1px solid var(--border);
    }
    .studio-nav a {
      flex: 1;
      color: var(--accent);
      text-align: center;
      padding: 13px 4px;
      font-size: 15px;
      font-weight: 600;
      text-underline-offset: 3px;
    }
    .studio-nav a:focus-visible { outline-offset: -3px; }
    aside { border-right: 0; padding: 14px; overflow: visible; }
    .row { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .row > *, select, input, textarea { min-width: 0; max-width: 100%; }
    button, select, input:not([type="checkbox"]) { min-height: 44px; }
    select, textarea, input[type="text"], input[type="number"] { font-size: 16px; }
    button { white-space: normal; overflow-wrap: anywhere; }
    main { padding: 14px; overflow: visible; }
    #preview { width: 100%; height: auto; max-height: 70vh; object-fit: contain; }
    .btn-row { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  }
  @media (max-width: 420px) {
    .row { grid-template-columns: minmax(0, 1fr); }
  }
</style>
</head>
<body>
  <nav class="studio-nav" aria-label="Studio sections">
    <a href="#studio-editor">Settings</a>
    <a href="#studio-preview">Preview</a>
  </nav>
  <aside id="studio-editor" tabindex="-1" aria-label="Settings">
    <header>
      <h1>flowmap studio <span class="badge">v1.0</span></h1>
    </header>
    <div class="row">
      <div>
        <label for="preset">Sample Dataset</label>
        <select id="preset"></select>
      </div>
      <div>
        <label for="theme">Theme</label>
        <select id="theme"></select>
      </div>
    </div>
    <div class="row">
      <div>
        <label for="title">Title</label>
        <input id="title" type="text" value="Federal Fiscal Flow — FY2026" />
      </div>
      <div>
        <label for="focus">Focus Node (optional)</label>
        <input id="focus" type="text" placeholder="e.g. Renewables" />
      </div>
    </div>
    <div class="row">
      <div>
        <label for="unit">Unit Suffix</label>
        <input id="unit" type="text" value="T" />
      </div>
      <div>
        <label for="unitPrefix">Unit Prefix</label>
        <input id="unitPrefix" type="text" value="$" />
      </div>
    </div>
    <div class="checks">
      <label><input id="particles" type="checkbox" checked /> Flow Particles</label>
      <label><input id="transparent" type="checkbox" /> Transparent Alpha</label>
    </div>
    <div>
      <label for="data">Flow Data (CSV: source,target,value,stage OR JSON)</label>
      <textarea id="data"></textarea>
    </div>
    <button class="primary" id="renderBtn">Update Live Preview</button>
    <div class="btn-row">
      <button onclick="downloadExport('png')">Export PNG</button>
      <button onclick="downloadExport('gif')">Export GIF</button>
      <button onclick="downloadExport('mp4')">Export MP4</button>
      <button onclick="downloadExport('webm')">Export WebM Alpha</button>
    </div>
  </aside>
  <main id="studio-preview" tabindex="-1" aria-label="Preview">
    <img id="preview" alt="Live Sankey preview" />
    <div id="status" role="status">Ready.</div>
  </main>
<script>
  async function init() {
    const res = await fetch('/api/meta');
    const meta = await res.json();
    const presetSel = document.getElementById('preset');
    for (const ds of meta.datasets) {
      const opt = document.createElement('option');
      opt.value = ds.name;
      opt.textContent = ds.title;
      presetSel.appendChild(opt);
    }
    const themeSel = document.getElementById('theme');
    for (const t of meta.themes) {
      const opt = document.createElement('option');
      opt.value = t.name;
      opt.textContent = t.display_name;
      themeSel.appendChild(opt);
    }
    presetSel.addEventListener('change', () => loadPreset(presetSel.value));
    themeSel.addEventListener('change', updatePreview);
    document.getElementById('renderBtn').addEventListener('click', updatePreview);
    await loadPreset(meta.datasets[0].name);
  }

  async function loadPreset(name) {
    const res = await fetch('/api/preset?name=' + encodeURIComponent(name));
    const p = await res.json();
    document.getElementById('title').value = p.title;
    document.getElementById('unit').value = p.unit || '';
    document.getElementById('unitPrefix').value = p.unit_prefix || '';
    document.getElementById('data').value = p.csv;
    document.getElementById('focus').value = '';
    await updatePreview();
  }

  function payload() {
    return {
      data: document.getElementById('data').value,
      title: document.getElementById('title').value,
      theme: document.getElementById('theme').value,
      focus_node: document.getElementById('focus').value.trim() || null,
      unit: document.getElementById('unit').value,
      unit_prefix: document.getElementById('unitPrefix').value,
      particles: document.getElementById('particles').checked,
      transparent: document.getElementById('transparent').checked,
    };
  }

  async function updatePreview() {
    const st = document.getElementById('status');
    st.textContent = 'Rendering 2x supersampled preview...';
    const res = await fetch('/api/preview', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(payload()),
    });
    const out = await res.json();
    if (!res.ok) {
      st.textContent = 'Error: ' + (out.error || res.statusText);
      return;
    }
    document.getElementById('preview').src = 'data:image/png;base64,' + out.image_base64;
    st.textContent = 'Rendered ' + out.width + 'x' + out.height + ' · ' + out.node_count + ' nodes · ' + out.link_count + ' links';
  }

  async function downloadExport(fmt) {
    const st = document.getElementById('status');
    st.textContent = 'Exporting ' + fmt.toUpperCase() + '...';
    const body = payload();
    body.format = fmt;
    const res = await fetch('/api/export', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body),
    });
    if (!res.ok) {
      const err = await res.json();
      st.textContent = 'Export error: ' + (err.error || res.statusText);
      return;
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'flowmap.' + fmt;
    a.click();
    URL.revokeObjectURL(url);
    st.textContent = 'Exported flowmap.' + fmt;
  }

  init();
</script>
</body>
</html>
"""


def parse_studio_dataset(body: dict[str, Any]) -> FlowDataset:
    """Parse CSV or JSON text from a Studio API request into a FlowDataset."""
    raw = str(body.get("data", "")).strip()
    if not raw:
        return get_builtin_dataset("national-budget")
    if raw.startswith("{"):
        ds = load_json_text(raw)
        if body.get("title"):
            ds.title = str(body["title"])
        return ds
    return load_csv_text(
        raw,
        title=str(body.get("title") or "Flow Diagram"),
        subtitle=str(body.get("subtitle") or ""),
        unit=str(body.get("unit") or ""),
        unit_prefix=str(body.get("unit_prefix") or ""),
    )


def _config_from_body(body: dict[str, Any], *, preview: bool = False) -> RenderConfig:
    return RenderConfig(
        width=int(body.get("width", 1280 if preview else 1600)),
        height=int(body.get("height", 720 if preview else 900)),
        theme=str(body.get("theme", "editorial-cream")),
        supersample=2,
        particles=bool(body.get("particles", True)),
        focus_node=str(body["focus_node"]) if body.get("focus_node") else None,
        transparent=bool(body.get("transparent", False)),
        fps=int(body.get("fps", 24)),
        duration=float(body.get("duration", 3.5)),
    )


class StudioHandler(BaseHTTPRequestHandler):
    """HTTP handler for the local flowmap studio UI."""

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return

    def _send_json(self, payload: dict[str, Any], status: int = HTTPStatus.OK) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/" or self.path.startswith("/index.html"):
            body = STUDIO_HTML.encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if self.path == "/api/meta":
            datasets = []
            for name in DATASET_NAMES:
                ds = get_builtin_dataset(name)
                datasets.append({"name": name, "title": ds.title})
            themes = [
                {"name": name, "display_name": THEMES[name].display_name}
                for name in THEME_NAMES
            ]
            self._send_json({"datasets": datasets, "themes": themes})
            return

        if self.path.startswith("/api/preset"):
            name = "national-budget"
            if "name=" in self.path:
                name = self.path.split("name=", 1)[1].split("&", 1)[0]
            try:
                ds = get_builtin_dataset(name)
            except ValueError as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            self._send_json(
                {
                    "name": name,
                    "title": ds.title,
                    "subtitle": ds.subtitle,
                    "unit": ds.unit,
                    "unit_prefix": ds.unit_prefix,
                    "csv": dataset_to_csv(ds),
                }
            )
            return

        self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:  # noqa: N802
        try:
            body = self._read_json()
            ds = parse_studio_dataset(body)
        except Exception as exc:
            self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if self.path == "/api/preview":
            try:
                cfg = _config_from_body(body, preview=True)
                img = render_frame(ds, cfg, progress=1.0, particle_phase=0.3)
                buf = io.BytesIO()
                img.save(buf, format="PNG")
                b64 = base64.b64encode(buf.getvalue()).decode("ascii")
                nodes = {lk.source for lk in ds.links} | {lk.target for lk in ds.links}
                self._send_json(
                    {
                        "image_base64": b64,
                        "width": img.width,
                        "height": img.height,
                        "node_count": len(nodes),
                        "link_count": len(ds.links),
                    }
                )
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if self.path == "/api/export":
            fmt = str(body.get("format", "png")).lower()
            cfg = _config_from_body(body, preview=False)
            mime_map = {
                "png": "image/png",
                "gif": "image/gif",
                "mp4": "video/mp4",
                "webm": "video/webm",
            }
            if fmt not in mime_map:
                self._send_json({"error": f"Unsupported format: {fmt}"}, status=HTTPStatus.BAD_REQUEST)
                return
            try:
                with tempfile.TemporaryDirectory(prefix="flowmap_studio_") as tmp:
                    out = Path(tmp) / f"flowmap.{fmt}"
                    if fmt == "png":
                        export_png(ds, out, cfg)
                    elif fmt == "gif":
                        export_gif(ds, out, cfg)
                    elif fmt == "mp4":
                        export_mp4(ds, out, cfg)
                    else:
                        export_webm(ds, out, cfg)
                    data = out.read_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", mime_map[fmt])
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Content-Disposition", f'attachment; filename="flowmap.{fmt}"')
                self.end_headers()
                self.wfile.write(data)
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.INTERNAL_SERVER_ERROR)
            return

        self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)


def create_studio_server(host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    """Create a ThreadingHTTPServer serving the flowmap studio UI."""
    return ThreadingHTTPServer((host, port), StudioHandler)


def run_studio(host: str = "127.0.0.1", port: int = 8765) -> None:
    """Start the local flowmap studio server and serve until interrupted."""
    server = create_studio_server(host=host, port=port)
    print(f"flowmap studio listening on http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
