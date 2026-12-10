"""CLI entrypoint for launching the Runeterra Advisor desktop overlay."""

from __future__ import annotations

import argparse
import sys

from runeterra_advisor.config import AppConfig
from runeterra_advisor.ddragon import CardCatalog


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="runeterra-advisor",
        description="Compliant read-only AI tactical overlay for Legends of Runeterra.",
    )
    parser.add_argument(
        "--mode",
        choices=["vision", "local_api", "mock"],
        default=None,
        help="Override initial capture source (vision = macOS iPhone Mirroring).",
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Start in Mock Simulator mode with an embedded Riot Local API server.",
    )
    parser.add_argument(
        "--sync-ddragon",
        action="store_true",
        help="Download official Riot Data Dragon card metadata JSONs and exit.",
    )
    args = parser.parse_args(argv)

    config = AppConfig.load()
    if args.mode:
        config.capture_mode = args.mode
    if args.mock:
        config.capture_mode = "mock"

    if args.sync_ddragon:
        catalog = CardCatalog(cache_dir=config.cache_dir, locale=config.ddragon_locale)
        count = catalog.sync_from_ddragon(progress_cb=print)
        print(f"Synced {count} card entries. Total indexed: {len(catalog)}")
        return 0

    from PySide6.QtWidgets import QApplication

    from runeterra_advisor.ui.overlay import OverlayWindow

    app = QApplication(sys.argv)
    app.setApplicationName("Runeterra Advisor")
    window = OverlayWindow(config=config, start_mock=args.mock)
    window.show()
    return int(app.exec())


if __name__ == "__main__":
    raise SystemExit(main())
