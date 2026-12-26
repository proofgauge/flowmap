"""Export pipelines for PNG, animated GIF, MP4 (H.264), and transparent-alpha WebM (VP9)."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from collections.abc import Iterator
from pathlib import Path

from PIL import Image

from flowmap._output import gif_delays, staged_output
from flowmap.layout import compute_layout
from flowmap.models import FlowDataset, RenderConfig
from flowmap.renderer import render_frame
from flowmap.themes import get_theme


def _require_ffmpeg() -> str:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError(
            "FFmpeg is required for MP4/WebM export. Install ffmpeg and ensure it is on PATH."
        )
    return ffmpeg


def iter_animation_frames(
    dataset: FlowDataset,
    config: RenderConfig,
) -> Iterator[Image.Image]:
    """Yield rendered frames for a smooth progressive left-to-right Sankey animation."""
    theme = get_theme(config.theme)
    layout = compute_layout(dataset, theme, width=config.width, height=config.height)
    total_frames = max(2, int(round(config.fps * config.duration)))
    reveal_frames = max(1, int(round(total_frames * config.reveal_fraction)))

    for i in range(total_frames):
        progress = min(1.0, i / max(reveal_frames - 1, 1))
        # Smooth continuous particle cycle (1.6 loops over full duration)
        particle_phase = (i / total_frames) * 1.6
        yield render_frame(
            dataset,
            config,
            layout=layout,
            progress=progress,
            particle_phase=particle_phase,
        )


def export_png(
    dataset: FlowDataset,
    output_path: str | Path,
    config: RenderConfig | None = None,
    *,
    progress: float = 1.0,
    particle_phase: float = 0.25,
) -> Path:
    """Render and save a single high-resolution PNG frame."""
    cfg = config or RenderConfig()
    final = Path(output_path)
    with staged_output(final) as out:
        img = render_frame(dataset, cfg, progress=progress, particle_phase=particle_phase)
        img.save(out, format="PNG", optimize=True)
        return final


def export_gif(
    dataset: FlowDataset,
    output_path: str | Path,
    config: RenderConfig | None = None,
) -> Path:
    """Render and save a smooth, palette-optimized animated GIF."""
    cfg = config or RenderConfig(width=1200, height=675, fps=20, duration=4.0)
    final = Path(output_path)
    with staged_output(final) as out:

        frames = list(iter_animation_frames(dataset, cfg))
        ffmpeg = shutil.which("ffmpeg")

        if ffmpeg and not cfg.transparent:
            # Use FFmpeg two-pass palettegen/paletteuse for museum-grade crisp GIFs
            with tempfile.TemporaryDirectory(prefix="flowmap_gif_") as tmp:
                tmp_path = Path(tmp)
                for idx, frame in enumerate(frames):
                    frame.convert("RGB").save(tmp_path / f"f_{idx:05d}.png", format="PNG")
                palette = tmp_path / "palette.png"
                pattern = str(tmp_path / "f_%05d.png")
                subprocess.run(
                    [
                        ffmpeg,
                        "-y",
                        "-framerate",
                        str(cfg.fps),
                        "-i",
                        pattern,
                        "-vf",
                        "palettegen=max_colors=256:stats_mode=diff",
                        str(palette),
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                )
                subprocess.run(
                    [
                        ffmpeg,
                        "-y",
                        "-framerate",
                        str(cfg.fps),
                        "-i",
                        pattern,
                        "-i",
                        str(palette),
                        "-lavfi",
                        "paletteuse=dither=sierra2_4a",
                        "-loop",
                        "0",
                        str(out),
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                )
            return final

        # Pure-Pillow fallback (also handles transparent GIFs)
        duration_ms = gif_delays(len(frames), cfg.fps)
        quantized = [f.convert("RGB").quantize(colors=256, method=Image.Quantize.MEDIANCUT) for f in frames]
        quantized[0].save(
            out,
            format="GIF",
            save_all=True,
            append_images=quantized[1:],
            duration=duration_ms,
            loop=0,
            optimize=True,
        )
        return final


def export_mp4(
    dataset: FlowDataset,
    output_path: str | Path,
    config: RenderConfig | None = None,
) -> Path:
    """Render and encode a broadcast-grade H.264 MP4 video via FFmpeg."""
    cfg = config or RenderConfig(width=1600, height=900, fps=30, duration=4.5)
    # Ensure even dimensions for yuv420p
    if cfg.width % 2 != 0 or cfg.height % 2 != 0:
        cfg = RenderConfig(
            width=cfg.width - (cfg.width % 2),
            height=cfg.height - (cfg.height % 2),
            theme=cfg.theme,
            supersample=cfg.supersample,
            show_values=cfg.show_values,
            show_percentages=cfg.show_percentages,
            show_stage_headers=cfg.show_stage_headers,
            particles=cfg.particles,
            particle_density=cfg.particle_density,
            focus_node=cfg.focus_node,
            transparent=False,
            ribbon_opacity=cfg.ribbon_opacity,
            fps=cfg.fps,
            duration=cfg.duration,
            reveal_fraction=cfg.reveal_fraction,
        )

    ffmpeg = _require_ffmpeg()
    final = Path(output_path)
    with staged_output(final) as out:

        cmd = [
            ffmpeg,
            "-y",
            "-f",
            "rawvideo",
            "-vcodec",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{cfg.width}x{cfg.height}",
            "-r",
            str(cfg.fps),
            "-i",
            "-",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-crf",
            "18",
            "-preset",
            "medium",
            "-movflags",
            "+faststart",
            str(out),
        ]
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        assert proc.stdin is not None
        try:
            for frame in iter_animation_frames(dataset, cfg):
                proc.stdin.write(frame.convert("RGB").tobytes())
        finally:
            proc.stdin.close()
        stderr = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
        ret = proc.wait()
        if ret != 0:
            raise RuntimeError(f"FFmpeg MP4 encoding failed (exit {ret}): {stderr[-500:]}")
        return final


def export_webm(
    dataset: FlowDataset,
    output_path: str | Path,
    config: RenderConfig | None = None,
) -> Path:
    """Render and encode a transparent-alpha VP9 WebM video via FFmpeg."""
    base = config or RenderConfig(width=1600, height=900, fps=30, duration=4.5, transparent=True)
    cfg = RenderConfig(
        width=base.width - (base.width % 2),
        height=base.height - (base.height % 2),
        theme=base.theme,
        supersample=base.supersample,
        show_values=base.show_values,
        show_percentages=base.show_percentages,
        show_stage_headers=base.show_stage_headers,
        particles=base.particles,
        particle_density=base.particle_density,
        focus_node=base.focus_node,
        transparent=True,
        ribbon_opacity=base.ribbon_opacity,
        fps=base.fps,
        duration=base.duration,
        reveal_fraction=base.reveal_fraction,
    )

    ffmpeg = _require_ffmpeg()
    final = Path(output_path)
    with staged_output(final) as out:

        cmd = [
            ffmpeg,
            "-y",
            "-f",
            "rawvideo",
            "-vcodec",
            "rawvideo",
            "-pix_fmt",
            "rgba",
            "-s",
            f"{cfg.width}x{cfg.height}",
            "-r",
            str(cfg.fps),
            "-i",
            "-",
            "-c:v",
            "libvpx-vp9",
            "-pix_fmt",
            "yuva420p",
            "-b:v",
            "0",
            "-crf",
            "24",
            "-auto-alt-ref",
            "0",
            str(out),
        ]
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        assert proc.stdin is not None
        try:
            for frame in iter_animation_frames(dataset, cfg):
                proc.stdin.write(frame.convert("RGBA").tobytes())
        finally:
            proc.stdin.close()
        stderr = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
        ret = proc.wait()
        if ret != 0:
            raise RuntimeError(f"FFmpeg WebM encoding failed (exit {ret}): {stderr[-500:]}")
        return final
