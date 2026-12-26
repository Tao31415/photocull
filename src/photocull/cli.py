"""Command-line interface.

Output contract: the JSON report goes to stdout when no ``--json`` path is
given, or to that file otherwise; human-readable progress goes to stderr.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing
import os
import shutil
import sys
from pathlib import Path

from . import __version__
from .dedupe import DEFAULT_THRESHOLD
from .models import PhotoResult, Report
from .pipeline import DEFAULT_MIN_SCORE, Config, run, top


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="photocull",
        description="Score photos for technical and aesthetic quality and emit metadata-rich JSON.",
    )
    p.add_argument("path", type=Path, help="Photo file or directory to scan.")
    p.add_argument("--json", dest="json_path", type=Path, help="Write the full JSON report here.")
    p.add_argument(
        "--stdout-json", action="store_true", help="Force the JSON report to stdout too."
    )
    p.add_argument(
        "--top",
        type=int,
        default=0,
        help="Pick the N best unique photos for --copy-to instead of using --min-score.",
    )
    p.add_argument(
        "--min-score",
        type=float,
        default=DEFAULT_MIN_SCORE,
        help=f"Score threshold for --copy-to (default {DEFAULT_MIN_SCORE}).",
    )
    p.add_argument("--copy-to", type=Path, help="Copy the selected photos into this directory.")
    p.add_argument("--workers", type=int, default=0, help="Worker processes (0 = auto).")
    p.add_argument("--no-dedupe", action="store_true", help="Do not suppress burst duplicates.")
    p.add_argument(
        "--dedupe-threshold",
        type=int,
        default=DEFAULT_THRESHOLD,
        help=f"Max dHash Hamming distance treated as a duplicate (default {DEFAULT_THRESHOLD}).",
    )
    p.add_argument(
        "--no-recursive", action="store_true", help="Do not descend into subdirectories."
    )
    p.add_argument("--quiet", action="store_true", help="Suppress the summary table on stderr.")
    p.add_argument("--version", action="version", version=f"photocull {__version__}")
    return p


def _auto_workers() -> int:
    # Scan throughput is disk-bound on spinning drives (~90 MB/s here); 4
    # decoders already saturate the link without thrashing the disk cache.
    return max(1, min(4, os.cpu_count() or 2))


def _print_summary(
    report: Report, min_score: float, selected: list[PhotoResult], limit: int = 20
) -> None:
    c = report.counts
    err = sys.stderr
    print(
        f"photocull {report.tool_version} · {c['scored']}/{c['total']} scored"
        f" · {c['duplicates']} duplicates suppressed"
        f" · {c['above_min']} ≥ {min_score:g}",
        file=err,
    )
    rows = selected[:limit]
    if not rows:
        return
    print(f"\n{'score':>5}  {'sharp':>5} {'exp':>5} {'comp':>5}  file", file=err)
    for r in rows:
        s = r.scores
        print(
            f"{s.total:5.2f}  {s.technical.sharpness:5.2f} "
            f"{s.technical.exposure:5.2f} {s.aesthetic.composition:5.2f}  {r.filename}",
            file=err,
        )


def main(argv: list[str] | None = None) -> int:
    # Required so worker processes can re-enter the frozen binary safely.
    multiprocessing.freeze_support()
    args = build_parser().parse_args(argv)
    root: Path = args.path.expanduser()
    if not root.exists():
        print(f"photocull: no such path: {root}", file=sys.stderr)
        return 2

    cfg = Config(
        root=root,
        recursive=not args.no_recursive,
        workers=args.workers if args.workers > 0 else _auto_workers(),
        min_score=args.min_score,
        dedupe=not args.no_dedupe,
        dedupe_threshold=args.dedupe_threshold,
    )
    report = run(cfg)

    unique = [r for r in report.photos if r.error is None and r.duplicate_of is None]
    if args.top and args.top > 0:
        selected = list(top(report, args.top))
        report.counts["kept"] = len(selected)
    else:
        selected = [r for r in unique if r.scores.total >= args.min_score]

    if args.copy_to:
        _copy_selected(selected, args.copy_to)

    payload = json.dumps(report.to_dict(), ensure_ascii=False, indent=2)
    if args.json_path:
        out = args.json_path.expanduser()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(payload + "\n", encoding="utf-8")
    if args.stdout_json or not args.json_path:
        print(payload)
    if not args.quiet:
        _print_summary(report, args.min_score, selected)
    if args.copy_to:
        print(f"copied {len(selected)} photos to {args.copy_to}", file=sys.stderr)
    return 0


def _copy_selected(selected: list[PhotoResult], dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    for r in selected:
        shutil.copy2(r.path, dest / r.filename)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
