"""Tests for the flowmap studio local HTTP server and API."""

from __future__ import annotations

import base64
import json
import threading
import urllib.request

from flowmap.studio import create_studio_server


def _request(url: str, data: dict | None = None) -> tuple[int, bytes, str]:
    body = json.dumps(data).encode("utf-8") if data is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(url, data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.status, resp.read(), resp.headers.get("Content-Type", "")


def test_studio_endpoints() -> None:
    server = create_studio_server(host="127.0.0.1", port=0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    try:
        status, html, ctype = _request(f"{base}/")
        assert status == 200
        assert "text/html" in ctype
        assert b"flowmap studio" in html

        status, raw_meta, _ = _request(f"{base}/api/meta")
        assert status == 200
        meta = json.loads(raw_meta)
        assert len(meta["datasets"]) == 3
        assert len(meta["themes"]) == 4

        status, raw_preset, _ = _request(f"{base}/api/preset?name=silk-road")
        assert status == 200
        preset = json.loads(raw_preset)
        assert "Han China" in preset["csv"]

        status, raw_prev, _ = _request(
            f"{base}/api/preview",
            data={
                "data": "source,target,value\nAlpha,Beta,40\nBeta,Gamma,40\n",
                "title": "Test Studio",
                "theme": "midnight-data",
                "width": 640,
                "height": 360,
            },
        )
        assert status == 200
        prev = json.loads(raw_prev)
        png_bytes = base64.b64decode(prev["image_base64"])
        assert png_bytes[:8] == b"\x89PNG\r\n\x1a\n"
        assert prev["node_count"] == 3

        status, exp_bytes, exp_ctype = _request(
            f"{base}/api/export",
            data={
                "data": "source,target,value\nAlpha,Beta,40\n",
                "theme": "editorial-cream",
                "format": "png",
                "width": 640,
                "height": 360,
            },
        )
        assert status == 200
        assert "image/png" in exp_ctype
        assert exp_bytes[:8] == b"\x89PNG\r\n\x1a\n"
    finally:
        server.shutdown()
        server.server_close()
