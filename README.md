# sc2-replayanalyzer

Turns a `.SC2Replay` into (1) a human-readable per-player event stream and
(2) deterministic macro-mistake findings. A genai coaching layer on top of
the findings is the planned next phase - identifying the mistakes comes
first, and that part must be verifiable, so it is pure rules over parsed
data, no model in the loop.

```
  0:00   12  Probe x12          |  === Findings ===
  0:12   13  Probe              |  Player 2: Aggression (Terran)
  0:17   14  Pylon              |    [moderate]  0:21  supply blocked for 14s (0:21-0:35)
  3:53   40  Warp Gate (research done)
  4:02   40  Gateway -> WarpGate|    [major   ]  6:40  supply blocked for 21s (6:40-7:01)
  4:09   40  WidowMine killed 5 Probes  [moderate]  7:33  no worker finished for 49s (~3 workers missed)
```

## Setup

```powershell
# siblings:
#   C:\...\AIProjects\zephyrus-sc2-parser   <- parser fork (required)
#   C:\...\AIProjects\sc2-replayanalyzer    <- this repo
pip install -e ..\zephyrus-sc2-parser
pip install -e .[dev]
```

The parser is intentionally not a pyproject dependency: a missing sibling
must fail loudly, not silently pull a stale PyPI version.

## Usage

```powershell
python -m sc2ra "C:\...\Replays\Multiplayer\my_game.SC2Replay"          # text report
python -m sc2ra "C:\...\my_game.SC2Replay" --player kath                # just my stream + findings
python -m sc2ra "C:\...\my_game.SC2Replay" --json                       # JSON report
python -m sc2ra "C:\...\my_game.SC2Replay" --html                       # visual viewer -> my_game.html
python -m sc2ra "C:\...\Replays\Multiplayer" --out-dir data\reports     # batch -> one .json each
python -m sc2ra data\reports --summary --player kath --min-build 97364  # recurring mistakes, live patch
```

## Web app (Next.js + Turso)

`web/` is a deployable viewer over the same reports: a games list with a
cross-game summary (recurring mistakes), and the full per-replay viewer
(charts, findings, event streams).

```powershell
cd web; npm install; npm run dev          # http://localhost:3000, file-based DB (web/sc2ra.db)
python -m sc2ra "C:\...\Replays\Multiplayer" --post http://localhost:3000/api/ingest
```

Deploy: create a Turso DB, set `TURSO_DATABASE_URL`, `TURSO_AUTH_TOKEN`, and
`INGEST_TOKEN` (see `web/.env.example`), deploy `web/` (e.g. Vercel), then
ingest with `--post https://your-app/api/ingest --token <INGEST_TOKEN>`.
Re-ingesting the same replay upserts by its sha256 hash - always idempotent.

## What's in the stream

Per player, chronological, `mm:ss  supply  text`:

- trained/warped units at completion time; buildings at construction start
- morphs (`Gateway -> WarpGate`, `Hatchery -> Lair`); cosmetic mode toggles
  (siege, burrow, depot lower) are suppressed
- upgrades at research completion, prettified (`+1 Ground Weapons`)
- macro abilities: Chrono Boost, MULE, Scan, Inject (with target when the
  replay resolves it)
- kills with attacker attribution, aggregated (`WidowMine killed 5 Probes`);
  MULE-expiry style same-player "kills" are filtered
- merged supply-block windows

## Findings (rule-based, thresholds at top of `detect.py`)

| code | what |
|------|------|
| `supply_block` | merged block windows >= 8s; severity by duration |
| `floating_resources` | unspent minerals/gas >= 600 sustained >= 25s (endgame tail skipped) |
| `worker_gap` | no worker completed for 25s (40s Zerg) during the macro phase, including production stopping entirely; stops at ~66 workers / 10:00 |

## Notes / known limits

- Parser is 1v1-only and needs 2 players (Zephyrus constraint) - single
  player vs AI practice replays currently fail to parse.
- Live 5.0.16 support lives in the parser fork: vendored protocols
  97364/97425 plus per-build gamedata (chrono ability id remapped 722->724,
  costs refreshed from the 5.0.16 engine dump). The JSON report also carries
  a ~30s-sampled per-player timeseries (workers, floats, income, army value)
  for the future coaching layer.
- `killed_by` can be unattributed if the killer died first; such deaths are
  not in the stream.
- Chronoboost target resolution depends on replay build; when unresolved the
  cast is still shown, untargeted.

## Layout

```
src/sc2ra/
  events.py    # parsed replay -> flat Event list (the only Zephyrus-facing code)
  render.py    # Events -> text stream (aggregation, friendly names)
  detect.py    # Events + timeline -> Findings (thresholds live here)
  analyze.py   # orchestration + JSON report shape
  __main__.py  # CLI
tests/         # real-replay fixtures (s2protocol-upstream sibling) + synthetic detector tests
```
