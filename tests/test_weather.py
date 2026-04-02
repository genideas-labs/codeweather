"""Tests for weather classification over aggregated project summaries."""

from __future__ import annotations

import json
from dataclasses import asdict

import pytest

from codeweather.git_history import ModuleStats, ProjectSummary
from codeweather.weather import (
    WEATHER_STATUSES,
    ModuleWeather,
    WeatherForecast,
    build_weather_forecast,
    classify_module_weather,
    classify_project_weather,
)


def _module_stats(module: str, commit_count: int, additions: int, deletions: int) -> ModuleStats:
    return ModuleStats(
        module=module,
        commit_count=commit_count,
        additions=additions,
        deletions=deletions,
    )


def _project_summary(
    modules: list[ModuleStats],
    *,
    commit_count: int,
    additions: int,
    deletions: int,
) -> ProjectSummary:
    return ProjectSummary(
        commit_count=commit_count,
        additions=additions,
        deletions=deletions,
        modules=modules,
    )


@pytest.mark.parametrize(
    ("stats", "expected"),
    [
        (_module_stats("root", 0, 0, 0), "sunny"),
        (_module_stats("root", 1, 3, 2), "sunny"),
        (_module_stats("root", 1, 6, 0), "partly_cloudy"),
        (_module_stats("root", 2, 20, 0), "partly_cloudy"),
        (_module_stats("root", 3, 21, 0), "cloudy"),
        (_module_stats("root", 4, 60, 0), "cloudy"),
        (_module_stats("root", 5, 61, 0), "rainy"),
        (_module_stats("root", 8, 150, 0), "rainy"),
        (_module_stats("root", 9, 151, 0), "stormy"),
    ],
)
def test_classify_module_weather_returns_one_allowed_status(stats: ModuleStats, expected: str) -> None:
    status = classify_module_weather(stats)

    assert status == expected
    assert status in WEATHER_STATUSES


def test_build_weather_forecast_sorts_modules_and_preserves_summary_metadata() -> None:
    summary = _project_summary(
        modules=[
            _module_stats("tests", 2, 6, 0),
            _module_stats("docs", 1, 0, 0),
            _module_stats("src", 4, 30, 5),
        ],
        commit_count=7,
        additions=36,
        deletions=5,
    )

    forecast = build_weather_forecast(summary)

    assert forecast.summary is summary
    assert forecast.project_weather == classify_project_weather(summary)
    assert [module.module for module in forecast.modules] == ["docs", "src", "tests"]
    assert forecast.modules == [
        ModuleWeather(module="docs", status="sunny", commit_count=1, additions=0, deletions=0),
        ModuleWeather(module="src", status="cloudy", commit_count=4, additions=30, deletions=5),
        ModuleWeather(module="tests", status="partly_cloudy", commit_count=2, additions=6, deletions=0),
    ]


def test_build_weather_forecast_handles_empty_summary() -> None:
    summary = _project_summary(modules=[], commit_count=0, additions=0, deletions=0)

    forecast = build_weather_forecast(summary)

    assert forecast == WeatherForecast(summary=summary, modules=[])
    assert forecast.summary is summary
    assert forecast.modules == []
    assert forecast.project_weather == "sunny"


def test_weather_forecast_is_json_serializable() -> None:
    summary = _project_summary(
        modules=[_module_stats("src", 1, 3, 2)],
        commit_count=1,
        additions=3,
        deletions=2,
    )

    forecast = build_weather_forecast(summary)
    payload = asdict(forecast)

    encoded = json.dumps(payload, sort_keys=True)
    decoded = json.loads(encoded)

    assert decoded == payload
    assert payload["project_weather"] in WEATHER_STATUSES
    assert payload["modules"][0]["status"] in WEATHER_STATUSES


def test_module_weather_rejects_invalid_status() -> None:
    with pytest.raises(ValueError, match="weather status"):
        ModuleWeather(
            module="src",
            status="windy",
            commit_count=1,
            additions=1,
            deletions=0,
        )
