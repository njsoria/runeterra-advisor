# Runeterra Advisor

A compliant, **read-only** AI tactical coach and transparent floating desktop overlay for **Legends of Runeterra**, built with Python, PySide6, and the Google Gemini API.

Designed specifically to work seamlessly in **two modes**:
1. **macOS + iPhone Mirroring (Vision Mode)** — Riot's local `localhost:21337` API only exists in the Windows desktop client. On macOS, Runeterra Advisor auto-detects your **iPhone Mirroring** window, captures read-only frames on demand (or automatically when the board visually changes), combines them with your pasted LoR Deck Code, and sends them to **Gemini Vision (`gemini-2.5-flash`)** for structured tactical play recommendations.
2. **Windows / Local Client Mode (`localhost:21337`) + Mock Simulator** — Polls Riot's official read-only Local Game Client API (`/static-decklist`, `/positional-rectangles`, `/game-result`), enriches every card with official Riot Data Dragon metadata, tracks remaining deck draw probabilities, and feeds live board context to Gemini.

> **Compliance Notice:** Runeterra Advisor is strictly read-only. It never automates gameplay, reads game memory, injects into game processes, or simulates mouse/keyboard input. All moves are executed manually by the player.

---

## Features

- **Transparent Always-On-Top HUD (`PySide6`)**: Frameless dark glassmorphism overlay with drag-to-move, opacity slider, collapse toggle, and `Ctrl+Shift+A` / `Cmd+Shift+A` quick-analyze shortcut.
- **macOS iPhone Mirroring Auto-Detection**: Discovers the `iPhone Mirroring` window via native macOS Quartz (`CGWindowListCopyWindowInfo`), captures cleanly via `screencapture`, and uses perceptual frame diffing so Auto-Watch only calls Gemini when the game state actually changes.
- **Offline Riot LoR Deck Code Decoder**: Paste any LoR deck code (Base32 + VarInt) directly into the **Deck** tab (Tip: copy from LoR on iPhone -> paste on macOS via Universal Clipboard) to see exact remaining cards and next-turn draw odds.
- **Riot Data Dragon Card Catalog**: Built-in starter card catalog for instant offline demos plus one-click **Sync Data Dragon** to download official lightweight set JSONs from `dd.b.pvp.net`.
- **Embedded Mock Simulator**: Step through a realistic scripted match (Turn 1 -> Midgame Combat -> Turn 6 Lethal -> Menus) right inside the overlay without needing the Windows client open.

---

## Quick Start (macOS)

```bash
# 1. Create and activate a Python 3.11+ virtual environment
python3.11 -m venv .venv
source .venv/bin/activate

# 2. Install dependencies (editable + dev tools)
pip install -e ".[dev]"

# 3. Configure your Gemini API key
cp .env.example .env
# Edit .env and set GEMINI_API_KEY=...

# 4. Launch the overlay (defaults to iPhone Mirroring Vision mode on macOS)
runeterra-advisor
```

### Playing on macOS with iPhone Mirroring
1. Open **iPhone Mirroring** on macOS and launch **Legends of Runeterra**.
2. Grant **Screen Recording** permission to your terminal/Python app in *System Settings → Privacy & Security → Screen & System Audio Recording* (required by macOS for read-only window capture).
3. Launch `runeterra-advisor` — it auto-selects `iPhone Mirroring` in the window picker.
4. *(Optional)* Copy your deck code from LoR on iPhone and paste it into the **Deck** tab so Gemini knows your remaining outs and draw probabilities.
5. Click **Analyze Now** (or check **Auto-analyze when board changes**) to get structured manual play advice.

### Try the Built-In Mock Simulator (No Game Required)

```bash
runeterra-advisor --mock
```

Or run the standalone mock Riot Local API server on port `21337`:

```bash
runeterra-mock-server
```

### Sync Full Data Dragon Card Metadata

```bash
runeterra-advisor --sync-ddragon
```

---

## Development & Testing

```bash
pytest
ruff check src tests
```

## Branching Strategy

- `main`: stable releases and reviewed merges
- `nate/<type>/<short-description>`: feature, fix, and chore branches merged via PR into `main`
