"""Tests for module-level commit history aggregation."""

from __future__ import annotations

from datetime import datetime, timezone

from codeweather.git_history import CommitDelta, FileDelta, ModuleStats
from codeweather.module_stats import aggregate_module_stats


UTC = timezone.utc


def _file(
    module: str,
    path: str,
    additions: int,
    deletions: int,
    *,
    is_binary: bool = False,
) -> FileDelta:
    return FileDelta(
        path=path,
        module=module,
        additions=additions,
        deletions=deletions,
        is_binary=is_binary,
    )


def _commit(sha: str, *, files: tuple[FileDelta, ...], timestamp: datetime | None = None) -> CommitDelta:
    resolved_timestamp = timestamp if timestamp is not None else datetime(2024, 1, 1, tzinfo=UTC)
    return CommitDelta(
        sha=sha,
        timestamp=resolved_timestamp,
        author_name="Test User",
        author_email="test@example.com",
        message=sha,
        additions=sum(file_delta.additions for file_delta in files),
        deletions=sum(file_delta.deletions for file_delta in files),
        files=files,
    )


def test_aggregate_module_stats_counts_each_commit_once_per_module_and_sorts() -> None:
    commits = [
        _commit(
            "a" * 40,
            files=(
                _file("src", "src/app.py", 2, 0),
                _file("src", "src/helpers.py", 1, 1),
                _file("tests", "tests/test_app.py", 0, 1),
            ),
        ),
        _commit(
            "b" * 40,
            files=(
                _file("src", "src/cli.py", 0, 3),
                _file("docs", "docs/guide.md", 4, 0),
            ),
        ),
    ]

    assert aggregate_module_stats(commits) == [
        ModuleStats(module="docs", commit_count=1, additions=4, deletions=0),
        ModuleStats(module="src", commit_count=2, additions=3, deletions=4),
        ModuleStats(module="tests", commit_count=1, additions=0, deletions=1),
    ]


def test_aggregate_module_stats_excludes_zero_sum_modules() -> None:
    commits = [
        _commit(
            "c" * 40,
            files=(
                _file("assets", "assets/logo.bin", 0, 0, is_binary=True),
            ),
        ),
        _commit(
            "d" * 40,
            files=(
                _file("legacy", "legacy/renamed.py", 0, 0),
            ),
        ),
    ]

    assert aggregate_module_stats(commits) == []


def test_aggregate_module_stats_counts_zero_delta_touches_for_reported_modules() -> None:
    commits = [
        _commit(
            "e" * 40,
            files=(
                _file("src", "src/old.py", 0, 0),
            ),
        ),
        _commit(
            "f" * 40,
            files=(
                _file("src", "src/new.py", 1, 1),
            ),
        ),
        _commit(
            "g" * 40,
            files=(
                _file("assets", "assets/logo.bin", 0, 0, is_binary=True),
            ),
        ),
    ]

    assert aggregate_module_stats(commits) == [
        ModuleStats(module="src", commit_count=2, additions=1, deletions=1),
    ]


def test_aggregate_module_stats_returns_empty_list_for_no_commits() -> None:
    assert aggregate_module_stats([]) == []
