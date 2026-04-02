"""JSON report writing for codeweather.

The report layer reuses the shared analysis and weather forecast pipeline so the
JSON output stays consistent with the terminal renderer.
"""

from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path
import tempfile

from codeweather.git_history import AnalysisRequest, GitHistoryResult, collect_commit_deltas
from codeweather.weather import build_weather_forecast

__all__ = ["build_report_payload", "write_json_report"]


def build_report_payload(result: GitHistoryResult) -> dict[str, object]:
    """Convert a parsed analysis result into a JSON-serializable report payload."""

    forecast = build_weather_forecast(result.summary)
    return {
        "analysis": {
            "repository_path": str(result.repository_path),
            "days": result.days,
            "cutoff": result.cutoff.isoformat(),
            "window_start": result.window_start.isoformat(),
        },
        "forecast": asdict(forecast),
    }


def _write_atomic_json(output_path: Path, payload: dict[str, object]) -> None:
    """Write JSON to ``output_path`` through a temporary file in the same directory."""

    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    temp_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            delete=False,
            dir=output_path.parent,
            prefix=f".{output_path.name}.",
            suffix=".tmp",
        ) as temp_file:
            temp_file.write(encoded)
            temp_name = temp_file.name

        Path(temp_name).replace(output_path)
    finally:
        if temp_name is not None:
            Path(temp_name).unlink(missing_ok=True)


def write_json_report(request: AnalysisRequest, output_path: Path | str) -> Path:
    """Analyze a repository window and write the resulting JSON report."""

    destination = Path(output_path)
    result = collect_commit_deltas(request)
    payload = build_report_payload(result)
    _write_atomic_json(destination, payload)
    return destination
