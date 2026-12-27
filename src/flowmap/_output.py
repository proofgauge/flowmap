"""Keep the previous export readable until its replacement is ready."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory


def check_destination(destination: Path, source: str | Path | None = None) -> Path:
    # Resolve the parent, including real directory symlinks and missing/..
    # components. Keep the last component intact to reject output symlinks.
    target = destination.parent.resolve() / destination.name
    if source and target.is_file() and Path(source).is_file() and target.samefile(source):
        raise ValueError("Choose an output different from the input dataset")
    if target.is_symlink() or (target.exists() and not target.is_file()):
        raise ValueError(f"Choose a regular output file: {destination}")
    return target


@contextmanager
def staged_output(destination: Path, source: str | Path | None = None) -> Iterator[Path]:
    """Preserve the extension for encoders and keep rename on one filesystem."""
    destination.parent.mkdir(exist_ok=True, parents=True)
    target = check_destination(destination, source)
    with TemporaryDirectory(prefix=".flowmap-", dir=target.parent) as directory:
        staged = Path(directory) / destination.name
        yield staged
        if not staged.is_file() or not staged.stat().st_size:
            raise RuntimeError(f"No data produced for {destination.name}")
        if check_destination(destination, source) != target:
            raise ValueError("Output directory changed during export")
        if target.is_file():
            staged.chmod(target.stat().st_mode & 0o777)
        staged.replace(target)


def gif_delays(count: int, fps: float) -> list[int]:
    """Round cumulative times to GIF ticks. Pillow takes milliseconds."""
    if not 0 < fps <= 100:
        raise ValueError("GIF frame rate must be positive and at most 100 fps")
    ticks = [round(index * 100 / fps) for index in range(count + 1)]
    return [10 * (end - start) for start, end in zip(ticks[:-1], ticks[1:], strict=True)]
