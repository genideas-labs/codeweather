"""Tests for JSON report serialization."""

from __future__ import annotations

import json
import os
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
import subprocess

import pytest

import codeweather.report as report_module
from codeweather.git_history import AnalysisRequest, ModuleStats, ProjectSummary, collect_commit_deltas
from codeweather.weather import ModuleWeather, WeatherForecast, build_weather_forecast
from codeweather.report import write_json_report


UTC = timezone.utc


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


def _commit(repo: Path, message: str, when: datetime, *, allow_empty: bool = False) -> None:
    _git(repo, "add", "-A")
    commit_args = ["commit"]
    if allow_empty:
        commit_args.append("--allow-empty")
    commit_args.extend(["-m", message])
    _git(repo, *commit_args, when=when)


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


def test_write_json_report_uses_analysis_and_forecast_interfaces(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    request = AnalysisRequest(
        repository_path=tmp_path / "repo",
        days=4,
        cutoff=datetime(2024, 1, 10, 12, tzinfo=UTC),
    )
    output_path = tmp_path / "report.json"

    summary = _summary(
        modules=[ModuleStats(module="src", commit_count=1, additions=1, deletions=0)],
        commit_count=1,
        additions=1,
        deletions=0,
    )
    forecast = WeatherForecast(
        summary=summary,
        modules=[
            ModuleWeather(
                module="src",
                status="stormy",
                commit_count=1,
                additions=1,
                deletions=0,
            )
        ],
    )
    result = SimpleNamespace(
        repository_path=request.repository_path,
        days=request.days,
        cutoff=request.cutoff,
        window_start=request.cutoff - timedelta(days=request.days),
        summary=summary,
    )
    calls: dict[str, object] = {}

    def fake_collect(received_request: AnalysisRequest) -> SimpleNamespace:
        calls["collect"] = received_request
        return result

    def fake_build(received_summary: ProjectSummary) -> WeatherForecast:
        calls["build"] = received_summary
        return forecast

    monkeypatch.setattr(report_module, "collect_commit_deltas", fake_collect)
    monkeypatch.setattr(report_module, "build_weather_forecast", fake_build)

    written_path = write_json_report(request, output_path)
    parsed = json.loads(output_path.read_text(encoding="utf-8"))

    assert written_path == output_path
    assert isinstance(calls["collect"], AnalysisRequest)
    assert calls["collect"] == request
    assert calls["build"] is summary
    assert parsed["analysis"] == {
        "repository_path": str(request.repository_path),
        "days": request.days,
        "cutoff": request.cutoff.isoformat(),
        "window_start": (request.cutoff - timedelta(days=request.days)).isoformat(),
    }
    assert parsed["forecast"] == asdict(forecast)
    assert parsed["forecast"]["modules"][0]["status"] == "stormy"


def test_write_json_report_serializes_real_forecast_and_preserves_module_order(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_repo(repo)

    cutoff = datetime(2024, 1, 10, 12, tzinfo=UTC)
    docs_time = cutoff - timedelta(days=3)
    src_time = cutoff - timedelta(days=2)
    tests_time = cutoff - timedelta(days=1)

    _write_text(repo, "tests/test_recent.py", "assert True\n")
    _commit(repo, "tests commit", tests_time)

    _write_text(repo, "src/app.py", "print('src')\n")
    _commit(repo, "src commit", src_time)

    _write_text(repo, "docs/guide.md", "# docs\n")
    _commit(repo, "docs commit", docs_time)

    request = AnalysisRequest(repository_path=repo, days=5, cutoff=cutoff)
    result = collect_commit_deltas(request)
    forecast = build_weather_forecast(result.summary)

    output_path = tmp_path / "report.json"
    written_path = write_json_report(request, output_path)
    parsed = json.loads(output_path.read_text(encoding="utf-8"))

    assert written_path == output_path
    assert parsed["analysis"] == {
        "repository_path": str(repo),
        "days": 5,
        "cutoff": cutoff.isoformat(),
        "window_start": result.window_start.isoformat(),
    }
    assert parsed["forecast"] == asdict(forecast)
    assert [module["module"] for module in parsed["forecast"]["modules"]] == [
        "docs",
        "src",
        "tests",
    ]
    assert [module["status"] for module in parsed["forecast"]["modules"]] == [
        module.status for module in forecast.modules
    ]
    assert result.summary.commit_count == 3
    assert result.summary.additions == 3
    assert result.summary.deletions == 0


def test_write_json_report_handles_empty_module_summary(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_repo(repo)

    cutoff = datetime(2024, 1, 10, 12, tzinfo=UTC)
    empty_commit_time = cutoff - timedelta(days=1)

    _commit(repo, "empty commit", empty_commit_time, allow_empty=True)

    request = AnalysisRequest(repository_path=repo, days=3, cutoff=cutoff)
    result = collect_commit_deltas(request)
    forecast = build_weather_forecast(result.summary)

    output_path = tmp_path / "report.json"
    write_json_report(request, output_path)
    parsed = json.loads(output_path.read_text(encoding="utf-8"))

    assert result.summary.modules == []
    assert parsed["forecast"] == asdict(forecast)
    assert parsed["forecast"]["modules"] == []
    assert parsed["forecast"]["summary"]["modules"] == []
    assert parsed["forecast"]["summary"]["commit_count"] == 1
    assert parsed["forecast"]["summary"]["additions"] == 0
    assert parsed["forecast"]["summary"]["deletions"] == 0
    assert parsed["forecast"]["project_weather"] == "sunny"


def test_write_json_report_overwrites_existing_file(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_repo(repo)

    cutoff = datetime(2024, 1, 10, 12, tzinfo=UTC)
    change_time = cutoff - timedelta(days=1)

    _write_text(repo, "src/app.py", "print('hello')\n")
    _commit(repo, "initial commit", change_time)

    request = AnalysisRequest(repository_path=repo, days=2, cutoff=cutoff)
    output_path = tmp_path / "report.json"
    output_path.write_text("stale content", encoding="utf-8")

    written_path = write_json_report(request, output_path)
    parsed = json.loads(output_path.read_text(encoding="utf-8"))

    assert written_path == output_path
    assert output_path.read_text(encoding="utf-8") != "stale content"
    assert parsed["forecast"]["summary"]["commit_count"] == 1
    assert parsed["forecast"]["summary"]["modules"] == [
        {
            "module": "src",
            "commit_count": 1,
            "additions": 1,
            "deletions": 0,
        }
    ]


def test_write_json_report_leaves_existing_file_unchanged_on_analysis_failure(
    tmp_path: Path,
) -> None:
    output_path = tmp_path / "report.json"
    sentinel = "keep me"
    output_path.write_text(sentinel, encoding="utf-8")

    request = AnalysisRequest(
        repository_path=tmp_path / "missing-repo",
        days=3,
        cutoff=datetime(2024, 1, 10, 12, tzinfo=UTC),
    )

    with pytest.raises(ValueError, match="repository path does not exist"):
        write_json_report(request, output_path)

    assert output_path.read_text(encoding="utf-8") == sentinel
