"""Tests for the top-level codeweather CLI wiring."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

import codeweather.cli as cli
from codeweather.git_history import AnalysisRequest


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _console_script_path() -> Path:
    script_path = Path(sys.executable).resolve().parent / "codeweather"
    if script_path.exists():
        return script_path

    venv_script_path = PROJECT_ROOT / ".venv" / "bin" / "codeweather"
    if venv_script_path.exists():
        return venv_script_path

    raise AssertionError("codeweather console script is not installed")


def test_main_forecast_uses_default_repository_window_and_writes_stdout(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    calls: dict[str, object] = {}

    def fake_render(repository_path: Path, days: int) -> str:
        calls["render"] = (repository_path, days)
        return "forecast dashboard"

    monkeypatch.setattr(cli, "render_dashboard", fake_render)

    exit_code = cli.main(["forecast"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.out == "forecast dashboard\n"
    assert captured.err == ""
    assert calls["render"] == (Path("."), 30)


def test_main_forecast_accepts_custom_path_and_days(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    calls: dict[str, object] = {}
    repository_path = tmp_path / "repo"

    def fake_render(repository_path_arg: Path, days: int) -> str:
        calls["render"] = (repository_path_arg, days)
        return "custom forecast"

    monkeypatch.setattr(cli, "render_dashboard", fake_render)

    exit_code = cli.main(["forecast", "--days", "14", "--path", str(repository_path)])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.out == "custom forecast\n"
    assert captured.err == ""
    assert calls["render"] == (repository_path, 14)


def test_main_report_uses_default_analysis_window_and_default_output(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    calls: dict[str, object] = {}

    def fake_write(request: AnalysisRequest, output_path: Path) -> Path:
        calls["write"] = (request, output_path)
        return output_path

    monkeypatch.setattr(cli, "write_json_report", fake_write)

    exit_code = cli.main(["report"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.out == ""
    assert captured.err == ""
    assert calls["write"] == (
        AnalysisRequest(repository_path=Path("."), days=30),
        Path("report.json"),
    )


def test_main_report_accepts_custom_path_days_and_output(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    calls: dict[str, object] = {}
    repository_path = tmp_path / "repo"
    output_path = tmp_path / "summary.json"

    def fake_write(request: AnalysisRequest, output_path_arg: Path) -> Path:
        calls["write"] = (request, output_path_arg)
        return output_path_arg

    monkeypatch.setattr(cli, "write_json_report", fake_write)

    exit_code = cli.main(
        [
            "report",
            "--days",
            "21",
            "--path",
            str(repository_path),
            "--output",
            str(output_path),
        ]
    )
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.out == ""
    assert captured.err == ""
    assert calls["write"] == (
        AnalysisRequest(repository_path=repository_path, days=21),
        output_path,
    )


@pytest.mark.parametrize(
    ("argv", "expected_message"),
    [
        (["does-not-exist"], "invalid choice"),
        (["forecast", "--days", "0"], "days must be a positive integer"),
    ],
)
def test_main_rejects_invalid_arguments(
    argv: list[str],
    expected_message: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    exit_code = cli.main(argv)
    captured = capsys.readouterr()

    assert exit_code == 2
    assert expected_message in captured.err


def test_codeweather_console_script_is_invokable() -> None:
    completed = subprocess.run(
        [str(_console_script_path()), "--help"],
        check=True,
        capture_output=True,
        text=True,
    )

    assert "usage:" in completed.stdout.lower()
