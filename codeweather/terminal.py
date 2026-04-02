"""Rich terminal dashboard rendering for codeweather."""

from __future__ import annotations

import argparse
from datetime import datetime
import shutil
import sys
from pathlib import Path
from typing import Sequence

from rich.console import Console, Group
from rich.panel import Panel
from rich.table import Table

from codeweather.git_history import AnalysisRequest, collect_commit_deltas
from codeweather.weather import (
    ModuleWeather,
    WeatherForecast,
    WeatherStatus,
    build_weather_forecast,
)

__all__ = [
    "build_dashboard",
    "build_module_table",
    "build_project_section",
    "main",
    "render_dashboard",
]


_ZERO_STATE_MESSAGE = "No modules with net changes in the selected window."
_WEATHER_DISPLAY: dict[WeatherStatus, str] = {
    "sunny": "☀️ Sunny",
    "partly_cloudy": "🌤️ Partly Cloudy",
    "cloudy": "☁️ Cloudy",
    "rainy": "🌧️ Rainy",
    "stormy": "⛈️ Stormy",
}


def _metric_table(rows: Sequence[tuple[str, str]]) -> Table:
    table = Table.grid(padding=(0, 1))
    table.add_column(style="bold", no_wrap=True)
    table.add_column(overflow="fold")
    for label, value in rows:
        table.add_row(label, value)
    return table


def _format_weather(status: WeatherStatus) -> str:
    return _WEATHER_DISPLAY[status]


def build_project_section(forecast: WeatherForecast) -> Panel:
    """Build the project summary section for a terminal dashboard."""

    summary = forecast.summary
    content = _metric_table(
        [
            ("Weather", _format_weather(forecast.project_weather)),
            ("Total commits", str(summary.total_commits)),
            ("Total additions", str(summary.total_additions)),
            ("Total deletions", str(summary.total_deletions)),
        ]
    )
    return Panel(content, title="Project", expand=False)


def build_module_table(forecast: WeatherForecast) -> Table:
    """Build a deterministic table of module weather rows."""

    table = Table(show_header=True, header_style="bold", box=None, expand=False, pad_edge=False)
    table.add_column("Module", overflow="fold")
    table.add_column("Weather", no_wrap=True)
    table.add_column("Commits", justify="right", no_wrap=True)
    table.add_column("Additions", justify="right", no_wrap=True)
    table.add_column("Deletions", justify="right", no_wrap=True)

    for module in forecast.modules:
        table.add_row(
            module.module,
            _format_weather(module.status),
            str(module.commit_count),
            str(module.additions),
            str(module.deletions),
        )

    return table


def _build_module_section(module: ModuleWeather) -> Panel:
    content = _metric_table(
        [
            ("Weather", _format_weather(module.status)),
            ("Commits", str(module.commit_count)),
            ("Additions", str(module.additions)),
            ("Deletions", str(module.deletions)),
        ]
    )
    return Panel(content, title=module.module, expand=False)


def build_dashboard(forecast: WeatherForecast) -> Group:
    """Compose the full Rich dashboard for a forecast."""

    sections: list[Panel] = [build_project_section(forecast)]
    if forecast.modules:
        sections.extend(_build_module_section(module) for module in forecast.modules)
    else:
        sections.append(Panel(_ZERO_STATE_MESSAGE, title="Modules", expand=False))
    return Group(*sections)


def _resolve_width(width: int | None) -> int:
    if width is not None:
        return width
    return shutil.get_terminal_size(fallback=(88, 24)).columns


def render_dashboard(
    repository_path: Path | str,
    days: int,
    cutoff: datetime | None = None,
    *,
    width: int | None = None,
) -> str:
    """Render a dashboard for the requested repository window and return plain text."""

    request = AnalysisRequest(repository_path=Path(repository_path), days=days, cutoff=cutoff)
    result = collect_commit_deltas(request)
    forecast = build_weather_forecast(result.summary)

    console = Console(
        record=True,
        width=_resolve_width(width),
        color_system=None,
        force_terminal=False,
    )
    console.print(build_dashboard(forecast))
    return console.export_text()


def _parse_cutoff(value: str) -> datetime:
    try:
        return datetime.fromisoformat(value)
    except ValueError as exc:  # pragma: no cover - argparse handles invalid CLI usage
        raise argparse.ArgumentTypeError(f"invalid cutoff datetime: {value!r}") from exc


def main(argv: Sequence[str] | None = None) -> int:
    """Command-line entry point for the dashboard renderer."""

    parser = argparse.ArgumentParser(prog="codeweather")
    parser.add_argument("repository_path", type=Path)
    parser.add_argument("days", type=int)
    parser.add_argument("--cutoff", type=_parse_cutoff)
    parser.add_argument("--width", type=int)
    args = parser.parse_args(argv)

    output = render_dashboard(
        args.repository_path,
        args.days,
        cutoff=args.cutoff,
        width=args.width,
    )
    sys.stdout.write(output)
    if not output.endswith("\n"):
        sys.stdout.write("\n")
    return 0
