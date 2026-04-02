"""Tests for git history parsing and normalization."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
import subprocess

import pytest

import codeweather.git_history as git_history
from codeweather.git_history import (
    AnalysisRequest,
    ModuleStats,
    ProjectSummary,
    classify_module,
    classify_project,
    collect_commit_deltas,
    parse_numstat_output,
)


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


def _write_binary(repo: Path, relative_path: str, content: bytes) -> None:
    file_path = repo / relative_path
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_bytes(content)


def _commit(repo: Path, message: str, when: datetime, *, allow_empty: bool = False) -> None:
    _git(repo, "add", "-A")
    commit_args = ["commit"]
    if allow_empty:
        commit_args.append("--allow-empty")
    commit_args.extend(["-m", message])
    _git(repo, *commit_args, when=when)


def test_collect_commit_deltas_filters_window_and_aggregates_summary(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_repo(repo)

    cutoff = datetime(2024, 1, 10, 12, tzinfo=UTC)
    old_time = cutoff - timedelta(days=8)
    boundary_time = cutoff - timedelta(days=5)
    recent_time = cutoff - timedelta(days=1)

    _write_text(repo, "legacy/old.py", "legacy = True\n")
    _commit(repo, "old commit", old_time)

    _write_text(repo, "src/pkg/app.py", "alpha\nbeta\n")
    _commit(repo, "boundary commit", boundary_time)

    _write_text(repo, "tests/test_recent.py", "assert True\n")
    _write_text(repo, "README.md", "project\n")
    _write_binary(repo, "assets/logo.bin", b"\x00\x01\x02")
    _commit(repo, "recent commit", recent_time)

    result = collect_commit_deltas(
        AnalysisRequest(repository_path=repo, days=5, cutoff=cutoff),
    )

    assert [commit.message for commit in result] == ["recent commit", "boundary commit"]
    assert result.window_start == cutoff - timedelta(days=5)
    assert result.cutoff == cutoff
    assert result.summary == classify_project(result)
    assert result.summary == ProjectSummary(
        commit_count=2,
        additions=4,
        deletions=0,
        modules=[
            ModuleStats(module="root", commit_count=1, additions=1, deletions=0),
            ModuleStats(module="src", commit_count=1, additions=2, deletions=0),
            ModuleStats(module="tests", commit_count=1, additions=1, deletions=0),
        ],
    )

    recent_commit = result[0]
    recent_files = {file_delta.path: file_delta for file_delta in recent_commit.files}
    assert recent_commit.additions == 2
    assert recent_commit.deletions == 0
    assert recent_files["tests/test_recent.py"].module == "tests"
    assert recent_files["tests/test_recent.py"].additions == 1
    assert recent_files["tests/test_recent.py"].deletions == 0
    assert recent_files["README.md"].module == "root"
    assert recent_files["README.md"].additions == 1
    assert recent_files["README.md"].deletions == 0
    assert recent_files["assets/logo.bin"].module == "assets"
    assert recent_files["assets/logo.bin"].is_binary is True
    assert recent_files["assets/logo.bin"].additions == 0
    assert recent_files["assets/logo.bin"].deletions == 0

    boundary_commit = result[1]
    assert boundary_commit.message == "boundary commit"
    assert boundary_commit.additions == 2
    assert boundary_commit.deletions == 0
    assert boundary_commit.files[0].module == "src"
    assert boundary_commit.files[0].path == "src/pkg/app.py"


def test_collect_commit_deltas_keeps_valid_ancestor_with_out_of_order_dates(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_repo(repo)

    cutoff = datetime(2024, 1, 13, 12, tzinfo=UTC)
    ancestor_time = cutoff - timedelta(days=1)
    pruning_time = cutoff - timedelta(days=4)
    head_time = cutoff - timedelta(days=2)

    _write_text(repo, "src/app.py", "ancestor\n")
    _commit(repo, "ancestor commit", ancestor_time)

    _write_text(repo, "src/app.py", "ancestor\npruning\n")
    _commit(repo, "pruning commit", pruning_time)

    _write_text(repo, "src/app.py", "ancestor\npruning\nhead\n")
    _commit(repo, "head commit", head_time)

    result = collect_commit_deltas(
        AnalysisRequest(repository_path=repo, days=3, cutoff=cutoff),
    )

    assert [commit.message for commit in result] == ["head commit", "ancestor commit"]
    assert result.summary == ProjectSummary(
        commit_count=2,
        additions=2,
        deletions=0,
        modules=[ModuleStats(module="src", commit_count=2, additions=2, deletions=0)],
    )


def test_collect_commit_deltas_returns_empty_result_outside_window(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_repo(repo)

    cutoff = datetime(2024, 1, 10, 12, tzinfo=UTC)
    old_time = cutoff - timedelta(days=10)

    _write_text(repo, "legacy/old.py", "legacy = True\n")
    _commit(repo, "old commit", old_time)

    result = collect_commit_deltas(
        AnalysisRequest(repository_path=repo, days=3, cutoff=cutoff),
    )

    assert result == []
    assert result.summary == ProjectSummary(commit_count=0, additions=0, deletions=0, modules=[])
    assert result.total_commits == 0
    assert result.total_additions == 0
    assert result.total_deletions == 0


def test_collect_commit_deltas_uses_since_as_filter_and_python_window_filter(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()

    cutoff = datetime(2024, 1, 10, 12, tzinfo=UTC)
    window_start = cutoff - timedelta(days=5)
    commit_time = cutoff - timedelta(days=1)
    output = (
        f"{'a' * 40}\x1f{int(commit_time.timestamp())}\x1fAda\x1fada@example.com\x1frecent commit\n"
        "1\t0\tsrc/app.py\n"
    )
    calls: list[list[str]] = []

    def fake_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append(cmd)
        if cmd[:2] == ["git", "rev-parse"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="true\n", stderr="")
        if cmd[:2] == ["git", "log"]:
            expected_since = f"--since-as-filter={window_start.isoformat(timespec='seconds')}"
            assert expected_since in cmd
            assert not any(part.startswith("--until=") for part in cmd)
            return subprocess.CompletedProcess(cmd, 0, stdout=output, stderr="")
        raise AssertionError(f"unexpected command: {cmd}")

    monkeypatch.setattr(git_history.subprocess, "run", fake_run)

    result = collect_commit_deltas(AnalysisRequest(repository_path=repo, days=5, cutoff=cutoff))

    assert [commit.message for commit in result] == ["recent commit"]
    assert result.window_start == window_start
    assert result.cutoff == cutoff
    assert any(cmd[:2] == ["git", "log"] for cmd in calls)


def test_collect_commit_deltas_normalizes_rename_rows(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_repo(repo)

    cutoff = datetime(2024, 1, 10, 12, tzinfo=UTC)
    base_time = cutoff - timedelta(days=2)
    rename_time = cutoff - timedelta(days=1)

    _write_text(repo, "src/old.txt", "line one\n")
    _commit(repo, "base commit", base_time)

    (repo / "dst").mkdir()
    _git(repo, "mv", "src/old.txt", "dst/new.txt")
    _commit(repo, "rename commit", rename_time)

    result = collect_commit_deltas(
        AnalysisRequest(repository_path=repo, days=3, cutoff=cutoff),
    )

    assert [commit.message for commit in result] == ["rename commit", "base commit"]
    rename_commit = result[0]
    assert rename_commit.files[0].path == "dst/new.txt"
    assert rename_commit.files[0].module == "dst"
    assert rename_commit.files[0].additions == 0
    assert rename_commit.files[0].deletions == 0
    assert rename_commit.files[0].is_binary is False
    assert rename_commit.additions == 0
    assert rename_commit.deletions == 0

    assert result.summary == ProjectSummary(
        commit_count=2,
        additions=1,
        deletions=0,
        modules=[ModuleStats(module="src", commit_count=1, additions=1, deletions=0)],
    )


def test_collect_commit_deltas_handles_merge_commits_without_file_stats(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_repo(repo)

    cutoff = datetime(2024, 1, 10, 12, tzinfo=UTC)
    base_time = cutoff - timedelta(days=2)
    feature_time = cutoff - timedelta(days=1, hours=12)
    merge_time = cutoff - timedelta(hours=6)

    _write_text(repo, "base.txt", "base\n")
    _commit(repo, "base commit", base_time)

    _git(repo, "checkout", "-b", "feature")
    _commit(repo, "feature empty", feature_time, allow_empty=True)
    _git(repo, "checkout", "-")
    _git(repo, "merge", "--no-ff", "feature", "-m", "merge empty feature", when=merge_time)

    result = collect_commit_deltas(
        AnalysisRequest(repository_path=repo, days=3, cutoff=cutoff),
    )

    assert [commit.message for commit in result] == [
        "merge empty feature",
        "feature empty",
        "base commit",
    ]
    assert result[0].files == ()
    assert result[0].additions == 0
    assert result[0].deletions == 0
    assert result.summary == ProjectSummary(
        commit_count=3,
        additions=1,
        deletions=0,
        modules=[ModuleStats(module="root", commit_count=1, additions=1, deletions=0)],
    )


def test_classify_module_groups_top_level_paths(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()

    assert classify_module("src/pkg/module.py") == "src"
    assert classify_module("README.md") == "root"
    assert classify_module("src/{old => new}.py") == "src"
    assert classify_module(str(repo / "tests/unit/test_example.py"), repository_root=repo) == "tests"


def test_parse_numstat_output_rejects_malformed_rows() -> None:
    output = (
        f"{'a' * 40}\x1f1700000000\x1fAda\x1fada@example.com\x1fbroken\n\n"
        "not-a-row\n"
    )

    with pytest.raises(ValueError, match="malformed numstat row"):
        parse_numstat_output(output)


@pytest.mark.parametrize("create_directory", [False, True])
def test_collect_commit_deltas_rejects_invalid_repository_paths(
    tmp_path: Path,
    create_directory: bool,
) -> None:
    cutoff = datetime(2024, 1, 10, 12, tzinfo=UTC)
    repo = tmp_path / ("not_repo" if create_directory else "missing")
    if create_directory:
        repo.mkdir()

    expected_message = "not a git repository" if create_directory else "does not exist"
    with pytest.raises(ValueError, match=expected_message):
        collect_commit_deltas(AnalysisRequest(repository_path=repo, days=1, cutoff=cutoff))


def test_collect_commit_deltas_rejects_non_positive_day_windows_before_git_call(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()

    def _boom(*args: object, **kwargs: object) -> None:
        raise AssertionError("git should not be called for an invalid window")

    monkeypatch.setattr(git_history.subprocess, "run", _boom)

    with pytest.raises(ValueError, match="positive integer"):
        collect_commit_deltas(
            AnalysisRequest(repository_path=repo, days=0, cutoff=datetime(2024, 1, 10, 12, tzinfo=UTC)),
        )
