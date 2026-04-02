"""Tests for the Rich terminal dashboard renderer."""

from __future__ import annotations

import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
import subprocess

import pytest
from rich.console import Console

import codeweather.terminal as terminal
from codeweather.git_history import AnalysisRequest, ModuleStats, ProjectSummary, collect_commit_deltas
from codeweather.weather import ModuleWeather, WeatherForecast, build_weather_forecast
from codeweather.terminal import build_module_table, build_project_section, render_dashboard


UTC = timezone.utc


def _render(renderable: object, *, width: int = 80) -> str:
    console = Console(record=True, width=width, force_terminal=False, color_system=None)
    console.print(renderable)
    return console.export_text()


def _git(repo: Path, *args: str, when: datetime | None = None) -> None:
    env = os.environ.copy()
    if when is not None:
        stamp = when.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S%z")
        env["GIT_AUTHOR_DATE"] = stamp
        env["GIT_COMMITTER_DATE"] = stamp

    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Test User",
            "-c",
            "user.email=test@example.com",
            *args,
        ],
        cwd=repo,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )


def _init_repo(repo: Path) -> None:
    _git(repo, "init", "-q")


def _write_text(repo: Path, relative_path: str, content: str) -> None:
    file_path = repo / relative_path
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(content, encoding="utf-8")


def _write_binary(repo: Path, relative_path: str, content: bytes) -> None:
    file_path = repo / relative_path
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_bytes(content)


def _commit(repo: Path, message: str, when: datetime) -> None:
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", message, when=when)


def _summary(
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


def test_build_project_section_shows_project_totals_and_weather() -> None:
    summary = _summary(
        modules=[],
        commit_count=7,
        additions=36,
        deletions=5,
    )
    forecast = build_weather_forecast(summary)

    output = _render(build_project_section(forecast), width=48)

    assert "Project" in output
    assert "🌧️ Rainy" in output
    assert "Total commits" in output
    assert "7" in output
    assert "Total additions" in output
    assert "36" in output
    assert "Total deletions" in output
    assert "5" in output


def test_build_module_table_renders_rows_in_alphabetical_order_and_preserves_statuses() -> None:
    summary = _summary(
        modules=[
            ModuleStats(module="tests", commit_count=2, additions=6, deletions=0),
            ModuleStats(module="docs", commit_count=1, additions=0, deletions=0),
            ModuleStats(module="src", commit_count=4, additions=30, deletions=5),
        ],
        commit_count=7,
        additions=36,
        deletions=5,
    )
    forecast = build_weather_forecast(summary)

    output = _render(build_module_table(forecast), width=80)

    assert [module.module for module in forecast.modules] == ["docs", "src", "tests"]
    assert output.index("docs") < output.index("src") < output.index("tests")
    assert "☀️ Sunny" in output
    assert "☁️ Cloudy" in output
    assert "🌤️ Partly Cloudy" in output


def test_render_dashboard_uses_existing_analysis_pipeline(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()

    cutoff = datetime(2024, 1, 10, 12, tzinfo=UTC)
    summary = _summary(
        modules=[ModuleStats(module="src", commit_count=1, additions=2, deletions=1)],
        commit_count=1,
        additions=2,
        deletions=1,
    )
    forecast = WeatherForecast(
        summary=summary,
        modules=[ModuleWeather(module="src", status="sunny", commit_count=1, additions=2, deletions=1)],
    )
    calls: dict[str, object] = {}

    def fake_collect(request: AnalysisRequest) -> SimpleNamespace:
        calls["collect"] = request
        return SimpleNamespace(summary=summary)

    def fake_build(received_summary: ProjectSummary) -> WeatherForecast:
        calls["build"] = received_summary
        return forecast

    monkeypatch.setattr(terminal, "collect_commit_deltas", fake_collect)
    monkeypatch.setattr(terminal, "build_weather_forecast", fake_build)

    output = render_dashboard(repo, 7, cutoff=cutoff, width=60)

    collected_request = calls["collect"]
    assert isinstance(collected_request, AnalysisRequest)
    assert collected_request.repository_path == repo
    assert collected_request.days == 7
    assert collected_request.cutoff == cutoff
    assert calls["build"] is summary
    assert "src" in output
    assert "☀️ Sunny" in output


def test_render_dashboard_shows_zero_state_when_no_commits_qualify(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_repo(repo)

    cutoff = datetime(2024, 1, 10, 12, tzinfo=UTC)
    old_time = cutoff - timedelta(days=10)

    _write_text(repo, "legacy/old.py", "legacy = True\n")
    _commit(repo, "old commit", old_time)

    output = render_dashboard(repo, 3, cutoff=cutoff, width=60)

    assert "Project" in output
    assert "☀️ Sunny" in output
    assert re.search(r"Total commits\s+0", output)
    assert re.search(r"Total additions\s+0", output)
    assert re.search(r"Total deletions\s+0", output)
    assert "No modules with net changes in the selected window." in output


def test_render_dashboard_renders_root_binary_and_rename_analysis_data(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_repo(repo)

    cutoff = datetime(2024, 1, 10, 12, tzinfo=UTC)
    base_time = cutoff - timedelta(days=8)
    root_time = cutoff - timedelta(days=4)
    binary_time = cutoff - timedelta(days=3)
    rename_time = cutoff - timedelta(days=1)

    _write_text(repo, "src/old.py", "print('old')\n")
    _commit(repo, "base src file", base_time)

    _write_text(repo, "README.md", "project\n")
    _commit(repo, "root docs", root_time)

    _write_binary(repo, "assets/logo.bin", b"\x00\x01\x02")
    _write_text(repo, "assets/notes.txt", "asset note\n")
    _commit(repo, "binary asset commit", binary_time)

    _git(repo, "mv", "src/old.py", "src/new.py")
    _write_text(repo, "src/new.py", "print('old')\nprint('new')\n")
    _commit(repo, "rename src file", rename_time)

    result = collect_commit_deltas(AnalysisRequest(repository_path=repo, days=5, cutoff=cutoff))

    assert [module.module for module in result.summary.modules] == ["assets", "root", "src"]

    output = render_dashboard(repo, 5, cutoff=cutoff, width=80)

    assert output.index("assets") < output.index("root") < output.index("src")
    assert "☁️ Cloudy" in output
    assert "☀️ Sunny" in output
