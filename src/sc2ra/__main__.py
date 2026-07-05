"""CLI: analyze a replay into a readable stream + macro findings.

  python -m sc2ra <replay.SC2Replay>            # text report to stdout
  python -m sc2ra <replay.SC2Replay> --json     # JSON report to stdout
  python -m sc2ra <dir> --out-dir data/reports  # batch: one .json per replay
  python -m sc2ra <reports-dir> --summary --player kath   # cross-game recap
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from sc2ra.analyze import (analyze_replay, report_to_ingest_dict,
                           report_to_json_dict, report_to_text, resolve_player)


def _analyze_one(path: Path, args: argparse.Namespace) -> int:
    try:
        report = analyze_replay(path, network=args.network)
        only_pid = resolve_player(report, args.player)
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    except Exception as e:
        print(f"error: {path.name}: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    if args.post:
        from sc2ra.post import PostError, post_report
        try:
            res = post_report(args.post, report_to_ingest_dict(report), token=args.token)
        except PostError as e:
            print(f"error: {e}", file=sys.stderr)
            return 1
        print(f"ingested {path.name}: {res}", file=sys.stderr)
    elif args.html:
        from sc2ra.render_html import render_html
        dest = Path(args.html) if args.html != "-" else Path(path.stem + ".html")
        dest.write_text(render_html(report), encoding="utf-8")
        print(f"wrote {dest}", file=sys.stderr)
    elif args.json:
        json.dump(report_to_json_dict(report), sys.stdout, indent=2, ensure_ascii=False)
        print()
    else:
        print(report_to_text(report, only_pid=only_pid))
    return 0


def _analyze_dir(src: Path, args: argparse.Namespace) -> int:
    out_dir = Path(args.out_dir)
    if not args.post:
        out_dir.mkdir(parents=True, exist_ok=True)
    replays = sorted(src.glob("*.SC2Replay"))
    if not replays:
        print(f"no .SC2Replay files in {src}", file=sys.stderr)
        return 1
    ok = fail = 0
    for r in replays:
        try:
            report = analyze_replay(r, network=args.network)
        except Exception as e:
            print(f"SKIP {r.name}: {type(e).__name__}: {e}", file=sys.stderr)
            fail += 1
            continue
        if args.post:
            from sc2ra.post import PostError, post_report
            try:
                post_report(args.post, report_to_ingest_dict(report), token=args.token)
            except PostError as e:
                print(f"SKIP {r.name}: {e}", file=sys.stderr)
                fail += 1
                continue
            ok += 1
            print(f"  ingested {r.name}", file=sys.stderr)
            continue
        dest = out_dir / (r.stem + ".json")
        with dest.open("w", encoding="utf-8") as f:
            json.dump(report_to_json_dict(report), f, indent=2, ensure_ascii=False)
        ok += 1
        print(f"  {r.name} -> {dest}", file=sys.stderr)
    print(f"analyzed {ok}, skipped {fail}", file=sys.stderr)
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    # Player names are routinely non-ASCII; Windows redirects default to
    # cp1252, which would crash the report print.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(prog="sc2ra", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path", help="a .SC2Replay file or a directory of them")
    parser.add_argument("--json", action="store_true",
                        help="emit the JSON report instead of text")
    parser.add_argument("--html", nargs="?", const="-", metavar="PATH",
                        help="write a self-contained HTML viewer (default: "
                             "<replay-name>.html in the current directory)")
    parser.add_argument("--player", metavar="NAME_OR_PID",
                        help="show only this player's stream and findings "
                             "(name prefix or pid; text mode only)")
    parser.add_argument("--out-dir", default="data/reports",
                        help="output directory for directory mode")
    parser.add_argument("--network", action="store_true",
                        help="allow map downloads (Zerg creep dimensions; not "
                             "needed for the stream or findings)")
    parser.add_argument("--summary", action="store_true",
                        help="aggregate a directory of report .json files "
                             "for --player: recurring mistakes across games")
    parser.add_argument("--post", metavar="URL",
                        help="POST report JSON to the sc2ra web app "
                             "(e.g. http://localhost:3000/api/ingest)")
    parser.add_argument("--token", default=None,
                        help="bearer token for --post (matches the app's INGEST_TOKEN)")
    parser.add_argument("--min-build", type=int, default=None,
                        help="with --summary: only count games at or above "
                             "this base build (97364 = live 5.0.16)")
    args = parser.parse_args(argv)

    path = Path(args.path)
    if args.summary:
        if not args.player:
            parser.error("--summary requires --player")
        from sc2ra.summarize import load_reports, summarize, summary_to_text
        reports = load_reports(path)
        if not reports:
            print(f"error: no report .json files in {path} "
                  "(run batch analysis first)", file=sys.stderr)
            return 2
        try:
            print(summary_to_text(summarize(reports, args.player,
                                            min_build=args.min_build)))
        except ValueError as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
        return 0
    if path.is_dir():
        return _analyze_dir(path, args)
    if not path.exists():
        print(f"error: {path} does not exist", file=sys.stderr)
        return 2
    return _analyze_one(path, args)


if __name__ == "__main__":
    sys.exit(main())
