"""Command-line interface for codeweather."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Sequence

from codeweather.git_history import AnalysisRequest
from codeweather.report import write_json_report
from codeweather.terminal import render_dashboard

__all__ = ["main"]


def _positive_int(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid positive integer: {value!r}") from exc

    if parsed <= 0:
        raise argparse.ArgumentTypeError("days must be a positive integer")
    return parsed


def _add_analysis_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--days",
        type=_positive_int,
        default=30,
        help="number of days to analyze",
    )
    parser.add_argument(
        "--path",
        type=Path,
        default=Path("."),
        help="repository path to analyze",
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="codeweather",
        description="Analyze a git repository and render a code weather forecast.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    forecast_parser = subparsers.add_parser(
        "forecast",
        help="render the terminal forecast",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    _add_analysis_arguments(forecast_parser)

    report_parser = subparsers.add_parser(
        "report",
        help="write a JSON report",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    _add_analysis_arguments(report_parser)
    report_parser.add_argument(
        "--output",
        type=Path,
        default=Path("report.json"),
        help="output file path",
    )

    return parser


def _write_stdout(text: str) -> None:
    sys.stdout.write(text)
    if not text.endswith("\n"):
        sys.stdout.write("\n")


def _run_forecast(repository_path: Path, days: int) -> int:
    """Render the terminal forecast for the selected repository window."""

    output = render_dashboard(repository_path, days)
    _write_stdout(output)
    return 0


def _run_report(repository_path: Path, days: int, output_path: Path) -> int:
    """Write a JSON report for the selected repository window."""

    request = AnalysisRequest(repository_path=repository_path, days=days)
    write_json_report(request, output_path)
    return 0


def _exit_code(exc: SystemExit) -> int:
    if isinstance(exc.code, int):
        return exc.code
    return 1


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for the ``codeweather`` console script."""

    parser = _build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return _exit_code(exc)

    try:
        if args.command == "forecast":
            return _run_forecast(args.path, args.days)
        if args.command == "report":
            return _run_report(args.path, args.days, args.output)
    except (OSError, RuntimeError, ValueError) as exc:
        sys.stderr.write(f"{parser.prog}: error: {exc}\n")
        return 1

    sys.stderr.write(f"{parser.prog}: error: unsupported command {args.command!r}\n")
    return 1
