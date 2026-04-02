"""Weather classification for aggregated project summaries.

The weather layer sits on top of the existing project summary data and assigns
one deterministic weather status to each aggregated module. It keeps the shared
forecast model JSON-friendly so terminal and report renderers can consume the
same object graph.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from codeweather.git_history import ModuleStats, ProjectSummary

__all__ = [
    "WEATHER_STATUSES",
    "WeatherStatus",
    "ModuleWeather",
    "WeatherForecast",
    "build_weather_forecast",
    "classify_module_weather",
    "classify_project_weather",
]


WEATHER_STATUSES = ("sunny", "partly_cloudy", "cloudy", "rainy", "stormy")
WeatherStatus = Literal["sunny", "partly_cloudy", "cloudy", "rainy", "stormy"]


def _validate_weather_status(status: str) -> None:
    if status not in WEATHER_STATUSES:
        raise ValueError(f"weather status must be one of {WEATHER_STATUSES}, got {status!r}")


def _classify_weather(commit_count: int, additions: int, deletions: int) -> WeatherStatus:
    """Map aggregated change totals to a single weather status."""

    total_changes = additions + deletions
    if total_changes == 0:
        return "sunny"
    if commit_count <= 1 and total_changes <= 5:
        return "sunny"
    if commit_count <= 2 and total_changes <= 20:
        return "partly_cloudy"
    if commit_count <= 4 and total_changes <= 60:
        return "cloudy"
    if commit_count <= 8 and total_changes <= 150:
        return "rainy"
    return "stormy"


@dataclass(frozen=True, slots=True)
class ModuleWeather:
    """Weather assignment for one aggregated module."""

    module: str
    status: WeatherStatus
    commit_count: int
    additions: int
    deletions: int

    def __post_init__(self) -> None:
        _validate_weather_status(self.status)

    @property
    def total_changes(self) -> int:
        return self.additions + self.deletions


@dataclass(frozen=True, slots=True)
class WeatherForecast:
    """Shared forecast result consumed by terminal and JSON renderers."""

    summary: ProjectSummary
    modules: list[ModuleWeather]
    project_weather: WeatherStatus = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "modules", sorted(self.modules, key=lambda item: item.module))
        object.__setattr__(self, "project_weather", classify_project_weather(self.summary))


def classify_module_weather(stats: ModuleStats) -> WeatherStatus:
    """Classify one aggregated module into exactly one weather status."""

    return _classify_weather(stats.commit_count, stats.additions, stats.deletions)


def classify_project_weather(summary: ProjectSummary) -> WeatherStatus:
    """Classify the overall project summary into one weather status."""

    return _classify_weather(summary.total_commits, summary.total_additions, summary.total_deletions)


def build_weather_forecast(summary: ProjectSummary) -> WeatherForecast:
    """Build the shared forecast model from project summary data."""

    module_weather = [
        ModuleWeather(
            module=stats.module,
            status=classify_module_weather(stats),
            commit_count=stats.commit_count,
            additions=stats.additions,
            deletions=stats.deletions,
        )
        for stats in summary.modules
    ]
    return WeatherForecast(summary=summary, modules=module_weather)
