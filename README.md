# sc2-replayanalyzer

> StarCraft 2 replay analysis toolkit — event streams, macro-mistake detection, and cross-game coaching summaries.

Turns a `.SC2Replay` file into **(1)** a human-readable per-player event stream and **(2)** deterministic, threshold-driven macro-mistake findings. The analysis is pure rules over parsed data — no model in the loop — so every finding is verifiable.

```
  0:00   12  Probe x12          |  === Findings ===
  0:12   13  Probe              |  Player 2: Aggression (Terran)
  0:17   14  Pylon              |    [moderate]  0:21  supply blocked for 14s (0:21-0:35)
  3:53   40  Warp Gate (research done)
  4:02   40  Gateway -> WarpGate|    [major   ]  6:40  supply blocked for 21s (6:40-7:01)
  4:09   40  WidowMine killed 5 Probes  [moderate]  7:33  no worker finished for 49s (~3 workers missed)
```

## Architecture

```
  .SC2Replay  →  zephyrus-sc2-parser  →  Event stream  →  Rule-based findings  →  Text / JSON / HTML / Web app
```

The project has two layers:

- **Python CLI** (`src/sc2ra/`) — parses replays, builds event streams, runs macro-mistake detectors, and outputs reports.
- **Web app** (`web/`) — a Next.js viewer that ingests reports via API, stores them in a SQLite/Turso database, and provides interactive charts, event streams, and cross-game recurring-mistake summaries.

## Features

### Single-replay analysis

- Parse any `.SC2Replay` (1v1) into a structured JSON report.
- **Event stream** — chronological, per-player log of units trained, buildings started/completed, morphs, upgrades, macro abilities (Chrono Boost, Inject, Scan, MULE…), kills, and supply-block windows.
- **Macro-mistake detection** — three deterministic detectors with tunable thresholds:

  | Code | What it detects | Severity |
  |------|----------------|----------|
  | `supply_block` | Supply blocked for ≥ 8 s (severity scales with duration) | minor / moderate / major |
  | `floating_resources` | Unspent minerals/gas ≥ 600 sustained for ≥ 25 s (endgame tail skipped) | minor / moderate / major |
  | `worker_gap` | No worker completed for ≥ 25 s (40 s for Zerg) during the macro phase, including production stopping entirely | minor / moderate / major |

- **Text report** — human-readable `mm:ss  supply  text` stream with aggregated kills and friendly ability names.
- **JSON report** — full structured data: metadata, events, findings, and a ~30 s-sampled per-player timeseries (supply, workers, floats, income, army value).
- **HTML viewer** — self-contained offline HTML file with interactive SVG charts, crosshair tooltip, findings timeline, and filterable event streams.

### Batch & cross-game analysis

- Analyze a directory of replays in one pass, outputting one `.json` per replay.
- **Cross-game summary** (`--summary --player <name>`) — tallies findings per code, detects recurring patterns (same mistake in the same 30 s window across ≥ 3 games and ≥ 20 % of games), and flags early-game patterns as likely build-order flaws.
- **Base-build filter** (`--min-build`) — restrict analysis to games on a specific engine build (e.g. `97364` for live patch 5.0.16).

### Web app

- **Games list** — browsable table of all ingested games with finding severity badges.
- **Replay viewer** — interactive charts (supply, workers, minerals floated, gas floated, army value), findings timeline, and per-player event streams with kind filters.
- **Cross-game summary** — per-player win/loss record, per-code finding counts, and recurring-mistake patterns.
- **Deployment** — file-based SQLite for local dev; Turso (libSQL) for production. Deploy to Vercel, Netlify, or any Next.js host.

## Project structure

```
sc2-replayanalyzer/
├── src/sc2ra/
│   ├── __main__.py          # CLI entry point (argparse)
│   ├── events.py            # Parsed replay → flat Event list (Zephyrus-facing code)
│   ├── render.py            # Events → human-readable text stream
│   ├── detect.py            # Rule-based macro-mistake detection (thresholds at top)
│   ├── analyze.py           # Orchestration: parse → events → findings → report
│   ├── render_html.py       # Self-contained HTML viewer generator
│   └── post.py              # POST report to web app /api/ingest
├── web/                     # Next.js web app
│   ├── app/
│   │   ├── api/ingest/route.ts   # Ingest endpoint (POST report JSON)
│   │   ├── page.tsx              # Games list + cross-game summary
│   │   ├── replay/[hash]/        # Per-replay viewer page
│   │   │   ├── page.tsx
│   │   │   └── Viewer.tsx
│   │   ├── layout.tsx
│   │   └── globals.css
│   ├── lib/
│   │   ├── db.ts                # SQLite/Turso database layer
│   │   ├── types.ts             # TypeScript interfaces (Report, Finding, Event, …)
│   │   ├── summary.ts           # Cross-game aggregation (synced with Python)
│   │   └── pretty.ts            # Time formatting + ability name mapping
│   ├── .env.example             # Environment variables for deployment
│   ├── package.json
│   └── next.config.ts
├── tests/                       # Pytest suite
│   ├── conftest.py              # Real-replay fixtures (PvT, ZvT)
│   ├── test_analyze.py          # End-to-end replay analysis tests
│   ├── test_summarize.py        # Cross-game summary logic tests
│   ├── test_detect.py           # Detector threshold tests
│   ├── test_events.py           # Event-building tests
│   ├── test_render.py           # Text rendering tests
│   ├── test_render_html.py      # HTML viewer tests
│   └── test_post.py             # POST endpoint tests
├── pyproject.toml               # Python package config (setuptools)
└── .gitignore
```

## Tech stack

| Layer | Technology |
|-------|-----------|
| Language | Python ≥ 3.11 |
| Parser | [zephyrus-sc2-parser](https://github.com/binlong09/zephyrus-sc2-parser) (sibling fork) |
| Testing | pytest |
| Web framework | Next.js 16 (App Router) |
| Database | SQLite (local dev) / Turso (production) |
| Frontend | React 19, TypeScript, inline SVG charts |
| Styling | CSS custom properties, light/dark mode via `prefers-color-scheme` |
| Packaging | setuptools |

## Installation

### Prerequisites

- Python 3.11+
- Node.js 18+ (for the web app)
- A `.SC2Replay` file to analyze

### Python CLI

The parser is a sibling checkout (intentionally not a pip dependency — a missing sibling fails loudly).

```bash
# Install the parser fork (sibling directory)
pip install -e ../zephyrus-sc2-parser

# Install this package
pip install -e .[dev]
```

### Web app

```bash
cd web
npm install
```

## Usage

### CLI

```bash
# Single replay → text report (stdout)
python -m sc2ra "my_game.SC2Replay"

# Single replay → just my player's stream and findings
python -m sc2ra "my_game.SC2Replay" --player kath

# Single replay → JSON report (stdout)
python -m sc2ra "my_game.SC2Replay" --json

# Single replay → self-contained HTML viewer
python -m sc2ra "my_game.SC2Replay" --html

# Batch: analyze all replays in a directory
python -m sc2ra "Replays/" --out-dir data/reports

# Cross-game summary for a specific player
python -m sc2ra data/reports --summary --player kath --min-build 97364

# POST reports to the web app during batch
python -m sc2ra "Replays/" --post http://localhost:3000/api/ingest
```

### CLI options

| Flag | Description |
|------|-------------|
| `--json` | Emit JSON report instead of text |
| `--html [PATH]` | Write a self-contained HTML viewer (default: `<replay-name>.html`) |
| `--player NAME_OR_PID` | Show only this player's stream and findings |
| `--out-dir DIR` | Output directory for batch mode (default: `data/reports`) |
| `--network` | Allow map downloads (needed for some custom maps) |
| `--summary` | Aggregate JSON reports for `--player`: recurring mistakes across games |
| `--post URL` | POST report to the web app's ingest endpoint |
| `--token TOKEN` | Bearer token for `--post` (matches the app's `INGEST_TOKEN`) |
| `--min-build N` | With `--summary`: only count games at or above this base build |

### Web app

```bash
cd web
npm run dev          # http://localhost:3000, file-based DB (web/sc2ra.db)
```

Ingest replays:

```bash
python -m sc2ra "Replays/" --post http://localhost:3000/api/ingest
```

### Deploying the web app

1. Create a Turso database:
   ```bash
   turso db create sc2ra
   turso db show sc2ra --url        # → TURSO_DATABASE_URL
   turso db tokens create sc2ra     # → TURSO_AUTH_TOKEN
   ```

2. Set environment variables (see `web/.env.example`):
   - `TURSO_DATABASE_URL` — Turso connection string
   - `TURSO_AUTH_TOKEN` — Turso auth token
   - `INGEST_TOKEN` — bearer token for the ingest endpoint (recommended for production)

3. Deploy `web/` (e.g. to Vercel), then ingest:
   ```bash
   python -m sc2ra "Replays/" --post https://your-app/api/ingest --token <INGEST_TOKEN>
   ```

Re-ingesting the same replay (same sha256 hash) upserts — always idempotent.

## What's in the event stream

Per player, chronological, `mm:ss  supply  text`:

- **Units** — trained/warped units at completion time
- **Buildings** — construction start times (build orders are read by start times)
- **Morphs** — `Gateway → WarpGate`, `Hatchery → Lair`, etc. Cosmetic mode toggles (siege, burrow, depot lower) are suppressed
- **Upgrades** — research completion, prettified (`+1 Ground Weapons`)
- **Abilities** — Chrono Boost, MULE, Scan, Inject (with target when the replay resolves it)
- **Kills** — attacker attribution, aggregated (`WidowMine killed 5 Probes`); same-player "kills" (MULE expiry) are filtered
- **Supply blocks** — merged windows with duration

## Data model

### Report (JSON)

```json
{
  "replay": "path/to/game.SC2Replay",
  "replay_hash": "sha256hex...",
  "map": "Lost and Found LE",
  "played_at": "2026-07-01T10:00:00",
  "game_length_s": 534,
  "base_build": 97425,
  "winner_pid": 1,
  "players": [
    { "pid": 1, "name": "Calm", "race": "Protoss", "mmr": 4500, "apm": 200, "result": "win" },
    { "pid": 2, "name": "Aggression", "race": "Terran", "mmr": 4500, "apm": 180, "result": "loss" }
  ],
  "events": [
    { "time_s": 0.0, "gameloop": 0, "pid": 1, "kind": "unit", "name": "Probe", "supply": 12 }
  ],
  "findings": [
    { "code": "supply_block", "pid": 2, "start_s": 21.0, "end_s": 35.0, "severity": "moderate", "message": "supply blocked for 14s (0:21-0:35)" }
  ],
  "timeseries": {
    "1": [
      { "time_s": 0.0, "supply": 12, "supply_cap": 200, "workers_active": 12, "minerals_floated": 0, "gas_floated": 0, "army_value": 0 }
    ]
  }
}
```

### Finding severity levels

| Severity | Criteria |
|----------|----------|
| `minor` | Short-lived or low-impact mistake |
| `moderate` | Noticeable macro leak |
| `major` | Significant, prolonged mistake (e.g. supply blocked ≥ 20 s, floated ≥ 1200 resources) |

## Known limits

- **1v1 only** — the parser requires exactly 2 players. Single-player vs AI practice replays currently fail to parse.
- **Live patch support** — lives in the parser fork (vendored protocols 97364/97425, per-build gamedata, chrono ability id remapped 722→724).
- **Unattributed kills** — `killed_by` can be null if the killer died first; such deaths are not in the stream.
- **Chronoboost targets** — resolution depends on replay build; when unresolved the cast is still shown, untargeted.

## Testing

```bash
# Run all tests
pytest

# Run a specific test file
pytest tests/test_detect.py -v
```

Tests use real replay fixtures from the `s2protocol-upstream` sibling checkout. If fixtures are missing, tests are skipped with a message.

## Future work

- **GenAI coaching layer** — natural-language coaching prose on top of the findings (findings come first, must be verifiable).
- **More matchup coverage** — expand beyond 1v1.
- **Build-order comparison** — compare a player's build to optimal templates.

## License

Proprietary — for personal/coaching use only.
