"""Tests for window matching, image resizing, and perceptual frame diffing."""

from __future__ import annotations

import io

from PIL import Image

from runeterra_advisor.capture import (
    WindowInfo,
    compute_frame_diff,
    find_preferred_window,
    resize_png_bytes,
)


def _solid_png(color: tuple[int, int, int], size: tuple[int, int] = (400, 800)) -> bytes:
    img = Image.new("RGB", size, color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_find_preferred_iphone_mirroring_window() -> None:
    windows = [
        WindowInfo(10, "Finder", "Desktop", 0, 0, 1000, 700),
        WindowInfo(42, "iPhone Mirroring", "Nate's iPhone", 100, 100, 420, 880),
        WindowInfo(99, "Terminal", "zsh", 200, 200, 800, 600),
    ]
    match = find_preferred_window(windows, "iPhone Mirroring")
    assert match is not None
    assert match.window_id == 42


def test_resize_png_bounds_longest_edge() -> None:
    big = _solid_png((20, 30, 40), size=(2880, 1440))
    resized = resize_png_bytes(big, max_edge=1440)
    with Image.open(io.BytesIO(resized)) as img:
        assert max(img.size) == 1440
        assert img.size == (1440, 720)


def test_compute_frame_diff_detects_change() -> None:
    dark = _solid_png((10, 10, 10))
    same = _solid_png((10, 10, 10))
    bright = _solid_png((240, 240, 240))

    assert compute_frame_diff(dark, same) == 0.0
    assert compute_frame_diff(dark, bright) > 0.8
