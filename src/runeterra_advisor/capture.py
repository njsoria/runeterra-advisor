"""Read-only window discovery and screenshot capture for macOS iPhone Mirroring."""

from __future__ import annotations

import io
import platform
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageChops, ImageStat


class CaptureError(RuntimeError):
    """Raised when capturing a game window or screen region fails."""


@dataclass(frozen=True)
class WindowInfo:
    """Metadata describing a capturable desktop window."""

    window_id: int
    owner_name: str
    title: str
    x: int
    y: int
    width: int
    height: int

    @property
    def display_label(self) -> str:
        title_part = f" — {self.title}" if self.title and self.title != self.owner_name else ""
        return f"{self.owner_name}{title_part} ({self.width}x{self.height})"


def list_windows(min_size: int = 120) -> list[WindowInfo]:
    """Enumerate visible on-screen windows (macOS Quartz; empty list on other OSes)."""
    if platform.system() != "Darwin":
        return []

    try:
        import Quartz  # type: ignore[import-not-found]
    except ImportError:
        return []

    options = (
        Quartz.kCGWindowListOptionOnScreenOnly
        | Quartz.kCGWindowListExcludeDesktopElements
    )
    raw_windows = Quartz.CGWindowListCopyWindowInfo(options, Quartz.kCGNullWindowID) or []

    results: list[WindowInfo] = []
    for win in raw_windows:
        layer = int(win.get("kCGWindowLayer", 0))
        if layer != 0:
            continue
        bounds = win.get("kCGWindowBounds") or {}
        width = int(bounds.get("Width", 0))
        height = int(bounds.get("Height", 0))
        if width < min_size or height < min_size:
            continue

        owner = str(win.get("kCGWindowOwnerName") or "").strip()
        title = str(win.get("kCGWindowName") or "").strip()
        window_id = int(win.get("kCGWindowNumber", 0))
        if not owner or window_id <= 0:
            continue

        # Skip our own overlay window if visible
        if owner.lower() in {"python", "runeterra advisor"} and "runeterra advisor" in title.lower():
            continue

        results.append(
            WindowInfo(
                window_id=window_id,
                owner_name=owner,
                title=title,
                x=int(bounds.get("X", 0)),
                y=int(bounds.get("Y", 0)),
                width=width,
                height=height,
            )
        )

    return results


def find_preferred_window(
    windows: list[WindowInfo], preferred_substring: str = "iPhone Mirroring"
) -> WindowInfo | None:
    """Return the first window matching `preferred_substring` (case-insensitive)."""
    needle = preferred_substring.strip().lower()
    if not needle:
        return windows[0] if windows else None

    for win in windows:
        if needle in win.owner_name.lower() or needle in win.title.lower():
            return win
    return None


def resize_png_bytes(png_bytes: bytes, max_edge: int = 1440) -> bytes:
    """Downscale Retina PNG screenshots to keep Gemini Vision fast and crisp."""
    with Image.open(io.BytesIO(png_bytes)) as img:
        img = img.convert("RGB")
        w, h = img.size
        longest = max(w, h)
        if longest > max_edge:
            scale = max_edge / float(longest)
            img = img.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.LANCZOS)
        out = io.BytesIO()
        img.save(out, format="PNG", optimize=True)
        return out.getvalue()


def compute_frame_diff(prev_png: bytes, curr_png: bytes) -> float:
    """Return normalized visual difference in [0.0, 1.0] between two PNG frames."""
    size = (96, 96)
    with Image.open(io.BytesIO(prev_png)) as img_a, Image.open(io.BytesIO(curr_png)) as img_b:
        a = img_a.convert("L").resize(size, Image.BILINEAR)
        b = img_b.convert("L").resize(size, Image.BILINEAR)
        diff = ImageChops.difference(a, b)
        mean_val = ImageStat.Stat(diff).mean[0]
        return float(mean_val) / 255.0


def capture_window_png(window_id: int, max_edge: int = 1440) -> bytes:
    """Capture a single macOS window by CGWindowID via native `screencapture`."""
    if platform.system() != "Darwin":
        raise CaptureError("Window capture by CGWindowID is currently supported on macOS.")

    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        tmp_path = Path(tmp.name)

    try:
        cmd = ["screencapture", "-x", "-o", "-l", str(window_id), str(tmp_path)]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=8)
        if proc.returncode != 0 or not tmp_path.exists() or tmp_path.stat().st_size == 0:
            stderr = proc.stderr.strip() or "Check macOS Screen Recording permission."
            raise CaptureError(f"screencapture failed for window {window_id}: {stderr}")
        raw_bytes = tmp_path.read_bytes()
    except subprocess.TimeoutExpired as exc:
        raise CaptureError("Timed out capturing window screenshot.") from exc
    finally:
        tmp_path.unlink(missing_ok=True)

    return resize_png_bytes(raw_bytes, max_edge=max_edge)


def capture_region_png(x: int, y: int, width: int, height: int, max_edge: int = 1440) -> bytes:
    """Capture a rectangular macOS screen region `(x, y, width, height)` as PNG bytes."""
    if platform.system() != "Darwin":
        raise CaptureError("Region capture via screencapture is currently supported on macOS.")

    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        tmp_path = Path(tmp.name)

    try:
        cmd = ["screencapture", "-x", "-R", f"{x},{y},{width},{height}", str(tmp_path)]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=8)
        if proc.returncode != 0 or not tmp_path.exists() or tmp_path.stat().st_size == 0:
            stderr = proc.stderr.strip() or "Check macOS Screen Recording permission."
            raise CaptureError(f"screencapture region failed: {stderr}")
        raw_bytes = tmp_path.read_bytes()
    except subprocess.TimeoutExpired as exc:
        raise CaptureError("Timed out capturing screen region.") from exc
    finally:
        tmp_path.unlink(missing_ok=True)

    return resize_png_bytes(raw_bytes, max_edge=max_edge)
