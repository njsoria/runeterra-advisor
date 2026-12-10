"""Built-in mock Riot LoR Local Game Client API server for testing and demos.

Serves compliant JSON payloads on `/static-decklist`, `/positional-rectangles`,
and `/game-result`, plus `/mock/advance` to step through scripted match states.
"""

from __future__ import annotations

import argparse
import json
import threading
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from runeterra_advisor.deck_code import encode_deck_code

SAMPLE_DECK: dict[str, int] = {
    "01DE045": 3,  # Cithria of Cloudfield (1)
    "01DE031": 3,  # Vanguard Defender (2)
    "01DE022": 3,  # Single Combat (2)
    "01DE002": 3,  # Vanguard Sergeant (3)
    "01DE039": 2,  # Riposte (4)
    "01DE001": 2,  # Relentless Pursuit (4)
    "01DE012": 3,  # Garen (5)
    "01DE044": 2,  # Radiant Guardian (5)
    "01NX012": 3,  # Legion Rearguard (1)
    "01NX004": 3,  # House Spider (2)
    "01NX020": 3,  # Draven (3)
    "01NX051": 3,  # Noxian Fervor (3)
    "01NX038": 3,  # Darius (6)
    "01NX002": 2,  # Decimate (6)
    "01PZ052": 2,  # Mystic Shot (2) - sample splash
}

SAMPLE_DECK_CODE = encode_deck_code(SAMPLE_DECK)


@dataclass
class MockMatchScenario:
    """Holds a sequence of scripted match frames for deterministic testing."""

    index: int = 0
    game_id: int = 101
    frames: list[dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.frames:
            self.frames = [
                # Frame 0: Turn 1 opening hand
                {
                    "label": "Turn 1 — Opening Hand",
                    "GameState": "InProgress",
                    "PlayerName": "Nate",
                    "OpponentName": "ShadowBot",
                    "Screen": {"ScreenWidth": 1920, "ScreenHeight": 1080},
                    "Rectangles": [
                        _rect(1001, "01DE045", 620, 140, True),  # Cithria in hand
                        _rect(1002, "01NX012", 780, 140, True),  # Legion Rearguard in hand
                        _rect(1003, "01DE022", 940, 140, True),  # Single Combat in hand
                        _rect(1004, "01NX020", 1100, 140, True),  # Draven in hand
                        _rect(2001, "face", 700, 1020, False),  # Opp hidden hand card
                    ],
                },
                # Frame 1: Turn 3 midgame board with combat decision
                {
                    "label": "Turn 3 — Midgame Combat Setup",
                    "GameState": "InProgress",
                    "PlayerName": "Nate",
                    "OpponentName": "ShadowBot",
                    "Screen": {"ScreenWidth": 1920, "ScreenHeight": 1080},
                    "Rectangles": [
                        _rect(1001, "01DE045", 640, 340, True),  # Cithria on backrow
                        _rect(1004, "01NX020", 880, 340, True),  # Draven on backrow
                        _rect(1003, "01DE022", 700, 140, True),  # Single Combat in hand
                        _rect(1005, "01NX051", 880, 140, True),  # Noxian Fervor in hand
                        _rect(1006, "01DE012", 1060, 140, True),  # Garen in hand
                        _rect(2010, "01SI053", 780, 740, False),  # Opponent Elise on board
                        _rect(2011, "01NX004", 980, 740, False),  # Opponent House Spider
                    ],
                },
                # Frame 2: Turn 6 lethal puzzle
                {
                    "label": "Turn 6 — Lethal / Overwhelm Push",
                    "GameState": "InProgress",
                    "PlayerName": "Nate",
                    "OpponentName": "ShadowBot",
                    "Screen": {"ScreenWidth": 1920, "ScreenHeight": 1080},
                    "Rectangles": [
                        _rect(1004, "01NX020", 720, 500, True),  # Draven attacking
                        _rect(1006, "01DE012", 940, 500, True),  # Garen attacking
                        _rect(1007, "01NX038", 740, 140, True),  # Darius in hand
                        _rect(1008, "01NX002", 920, 140, True),  # Decimate in hand
                        _rect(1009, "01DE039", 1100, 140, True),  # Riposte in hand
                        _rect(2010, "01SI053", 720, 620, False),  # Opponent Elise blocking
                        _rect(2012, "01FR024", 940, 620, False),  # Opponent Braum blocking
                    ],
                },
                # Frame 3: Post-game Menus
                {
                    "label": "Menus — Match Complete",
                    "GameState": "Menus",
                    "PlayerName": "Nate",
                    "OpponentName": None,
                    "Screen": {"ScreenWidth": 1920, "ScreenHeight": 1080},
                    "Rectangles": [],
                },
            ]

    def current_frame(self) -> dict[str, Any]:
        return self.frames[self.index % len(self.frames)]

    def advance(self) -> dict[str, Any]:
        self.index = (self.index + 1) % len(self.frames)
        if self.current_frame()["GameState"] == "Menus":
            self.game_id += 1
        return self.current_frame()

    def static_decklist(self) -> dict[str, Any]:
        if self.current_frame()["GameState"] != "InProgress":
            return {"DeckCode": None, "CardsInDeck": None}
        return {"DeckCode": SAMPLE_DECK_CODE, "CardsInDeck": SAMPLE_DECK}

    def positional_rectangles(self) -> dict[str, Any]:
        frame = self.current_frame()
        return {
            "PlayerName": frame["PlayerName"],
            "OpponentName": frame["OpponentName"],
            "GameState": frame["GameState"],
            "Screen": frame["Screen"],
            "Rectangles": frame["Rectangles"],
        }

    def game_result(self) -> dict[str, Any]:
        return {"GameID": self.game_id, "LocalPlayerWon": True}


def _rect(card_id: int, code: str, x: float, y: float, local: bool) -> dict[str, Any]:
    return {
        "CardID": card_id,
        "CardCode": code,
        "TopLeftX": x,
        "TopLeftY": y,
        "Width": 160.0,
        "Height": 230.0,
        "LocalPlayer": local,
    }


class MockRiotServer:
    """Thread-safe embedded mock Riot Local API HTTP server."""

    def __init__(self, host: str = "127.0.0.1", port: int = 21337) -> None:
        self.host = host
        self.port = port
        self.scenario = MockMatchScenario()
        self._lock = threading.Lock()
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}"

    def start(self) -> None:
        if self._httpd is not None:
            return

        scenario = self.scenario
        lock = self._lock

        class Handler(BaseHTTPRequestHandler):
            def _send_json(self, payload: dict[str, Any], status: int = 200) -> None:
                body = json.dumps(payload).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:  # noqa: N802
                with lock:
                    if self.path == "/static-decklist":
                        self._send_json(scenario.static_decklist())
                    elif self.path == "/positional-rectangles":
                        self._send_json(scenario.positional_rectangles())
                    elif self.path == "/game-result":
                        self._send_json(scenario.game_result())
                    elif self.path == "/mock/status":
                        frame = scenario.current_frame()
                        self._send_json(
                            {"index": scenario.index, "label": frame["label"]}
                        )
                    else:
                        self._send_json({"error": "not found"}, status=404)

            def do_POST(self) -> None:  # noqa: N802
                with lock:
                    if self.path == "/mock/advance":
                        frame = scenario.advance()
                        self._send_json(
                            {"index": scenario.index, "label": frame["label"]}
                        )
                    else:
                        self._send_json({"error": "not found"}, status=404)

            def log_message(self, format: str, *args: object) -> None:
                # Silence noisy per-poll HTTP logs
                return

        self._httpd = ThreadingHTTPServer((self.host, self.port), Handler)
        self.port = int(self._httpd.server_address[1])
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()

    def advance_phase(self) -> str:
        with self._lock:
            frame = self.scenario.advance()
            return str(frame["label"])

    def current_label(self) -> str:
        with self._lock:
            return str(self.scenario.current_frame()["label"])

    def stop(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None
            self._thread = None


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run a mock Riot LoR Local Game Client API server."
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=21337)
    args = parser.parse_args()

    server = MockRiotServer(host=args.host, port=args.port)
    server.start()
    print(f"Mock Riot LoR API listening on {server.base_url}")
    print(f"Current phase: {server.current_label()}")
    print("Press Enter to advance match phase, or Ctrl+C to quit.")
    try:
        while True:
            input()
            label = server.advance_phase()
            print(f"Advanced -> {label}")
    except (KeyboardInterrupt, EOFError):
        print("\nStopping mock server...")
    finally:
        server.stop()


if __name__ == "__main__":
    main()
