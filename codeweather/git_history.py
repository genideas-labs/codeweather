"""Git history parsing and normalization for codeweather.

The parser reads `git log --numstat` output, normalizes commit/file records, and
aggregates project totals for a strict day window. The implementation keeps the
raw git ingestion in one place so later presentation layers can reuse the same
commits and summary data.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import re
import subprocess
from pathlib import Path, PurePosixPath
from typing import Sequence, overload

__all__ = [
    "AnalysisRequest",
    "CommitDelta",
    "FileDelta",
    "GitHistoryResult",
    "ModuleStats",
    "ProjectSummary",
    "classify_module",
    "classify_project",
    "collect_commit_deltas",
    "parse_numstat_output",
]


_GIT_LOG_FORMAT = "%H%x1f%ct%x1f%an%x1f%ae%x1f%s"
_RENAME_PATTERN = re.compile(r"\{([^{}]*)\s=>\s([^{}]*)\}")
_SHA_PATTERN = re.compile(r"^[0-9a-f]{40}$")


def _format_git_date(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="seconds")


@dataclass(frozen=True, slots=True)
class AnalysisRequest:
    """Inputs required to analyze a repository over a day window."""

    repository_path: Path
    days: int
    cutoff: datetime | None = None


@dataclass(frozen=True, slots=True)
class FileDelta:
    """Normalized file-level git delta."""

    path: str
    module: str
    additions: int
    deletions: int
    is_binary: bool = False


@dataclass(frozen=True, slots=True)
class CommitDelta:
    """Normalized commit record parsed from git history."""

    sha: str
    timestamp: datetime
    author_name: str | None
    author_email: str | None
    message: str
    additions: int
    deletions: int
    files: tuple[FileDelta, ...]


@dataclass(frozen=True, slots=True)
class ModuleStats:
    """Per-module aggregated change statistics."""

    module: str
    commit_count: int
    additions: int
    deletions: int

    @property
    def total_commits(self) -> int:
        return self.commit_count

    @property
    def total_additions(self) -> int:
        return self.additions

    @property
    def total_deletions(self) -> int:
        return self.deletions


@dataclass(frozen=True, slots=True)
class ProjectSummary:
    """Project-level totals derived from a parsed commit dataset."""

    commit_count: int
    additions: int
    deletions: int
    modules: list[ModuleStats] = field(default_factory=list)

    @property
    def total_commits(self) -> int:
        return self.commit_count

    @property
    def total_additions(self) -> int:
        return self.additions

    @property
    def total_deletions(self) -> int:
        return self.deletions

    @property
    def module_stats(self) -> list[ModuleStats]:
        return self.modules


class GitHistoryResult(list[CommitDelta]):
    """Sequence-like parsed history result with summary metadata."""

    __slots__ = ("repository_path", "days", "cutoff", "window_start", "summary")

    repository_path: Path
    days: int
    cutoff: datetime
    window_start: datetime
    summary: ProjectSummary

    def __init__(
        self,
        commits: Sequence[CommitDelta],
        *,
        repository_path: Path,
        days: int,
        cutoff: datetime,
        window_start: datetime,
        summary: ProjectSummary,
    ) -> None:
        super().__init__(commits)
        self.repository_path = repository_path
        self.days = days
        self.cutoff = cutoff
        self.window_start = window_start
        self.summary = summary

    @property
    def commits(self) -> list[CommitDelta]:
        return list(self)

    @property
    def project_summary(self) -> ProjectSummary:
        return self.summary

    @property
    def module_stats(self) -> list[ModuleStats]:
        return self.summary.modules

    @property
    def total_commits(self) -> int:
        return self.summary.total_commits

    @property
    def total_additions(self) -> int:
        return self.summary.total_additions

    @property
    def total_deletions(self) -> int:
        return self.summary.total_deletions


def _normalize_cutoff(cutoff: datetime | None) -> datetime:
    if cutoff is None:
        return datetime.now(timezone.utc)
    if cutoff.tzinfo is None:
        return cutoff.replace(tzinfo=timezone.utc)
    return cutoff.astimezone(timezone.utc)


def _validate_day_window(days: int) -> None:
    if isinstance(days, bool) or not isinstance(days, int) or days <= 0:
        raise ValueError("days must be a positive integer")


def _validate_repository_path(repository_path: Path) -> None:
    if not repository_path.exists():
        raise ValueError(f"repository path does not exist: {repository_path}")
    if not repository_path.is_dir():
        raise ValueError(f"repository path is not a directory: {repository_path}")

    try:
        completed = subprocess.run(
            ["git", "rev-parse", "--is-inside-work-tree"],
            cwd=repository_path,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="surrogateescape",
            check=False,
        )
    except FileNotFoundError as exc:  # pragma: no cover - environment failure
        raise RuntimeError("git executable is not available") from exc

    if completed.returncode != 0 or completed.stdout.strip() != "true":
        raise ValueError(f"not a git repository: {repository_path}")


def _run_git_log(repository_path: Path, *, since: datetime) -> str:
    try:
        completed = subprocess.run(
            [
                "git",
                "log",
                "--numstat",
                "-M",
                f"--format={_GIT_LOG_FORMAT}",
                # Keep the walk intact so non-monotonic commit dates do not hide
                # valid ancestors; Python applies the full window filter below.
                f"--since-as-filter={_format_git_date(since)}",
            ],
            cwd=repository_path,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="surrogateescape",
            check=False,
        )
    except FileNotFoundError as exc:  # pragma: no cover - environment failure
        raise RuntimeError("git executable is not available") from exc

    if completed.returncode != 0:
        stderr = completed.stderr.strip()
        if "does not have any commits yet" in stderr:
            return ""
        raise RuntimeError(stderr or "git log failed")

    return completed.stdout


def _looks_like_commit_header(line: str) -> bool:
    fields = line.split("\x1f", 4)
    if len(fields) != 5:
        return False
    sha, epoch_text, _author_name, _author_email, _message = fields
    return bool(_SHA_PATTERN.fullmatch(sha) and epoch_text.isdigit())


def _normalize_git_path(path: str) -> str:
    normalized = path.replace("\\", "/")
    if "=>" in normalized:
        normalized = _RENAME_PATTERN.sub(lambda match: match.group(2), normalized)
        if " => " in normalized:
            normalized = normalized.split(" => ", 1)[1]
    return normalized


def classify_module(path: str, repository_root: Path | None = None) -> str:
    """Map a file path to a stable top-level module identifier."""

    candidate = _normalize_git_path(path)
    path_obj = Path(candidate)

    if repository_root is not None and path_obj.is_absolute():
        try:
            path_obj = path_obj.relative_to(repository_root)
        except ValueError:
            pass

    parts = PurePosixPath(str(path_obj).replace("\\", "/")).parts
    if not parts or parts == (".",):
        return "root"
    if len(parts) == 1:
        return "root"
    return parts[0]


def _parse_numstat_row(line: str) -> FileDelta:
    parts = line.split("\t", 2)
    if len(parts) != 3:
        raise ValueError(f"malformed numstat row: {line!r}")

    additions_text, deletions_text, raw_path = parts
    if not raw_path:
        raise ValueError(f"missing file path in numstat row: {line!r}")

    normalized_path = _normalize_git_path(raw_path)
    is_binary = additions_text == "-" and deletions_text == "-"

    if is_binary:
        additions = 0
        deletions = 0
    else:
        if additions_text == "-" or deletions_text == "-":
            raise ValueError(f"malformed numeric numstat row: {line!r}")
        try:
            additions = int(additions_text)
            deletions = int(deletions_text)
        except ValueError as exc:
            raise ValueError(f"malformed numeric numstat row: {line!r}") from exc

    return FileDelta(
        path=normalized_path,
        module=classify_module(normalized_path),
        additions=additions,
        deletions=deletions,
        is_binary=is_binary,
    )


def _build_commit_delta(
    *,
    sha: str,
    timestamp: datetime,
    author_name: str,
    author_email: str,
    message: str,
    files: Sequence[FileDelta],
) -> CommitDelta:
    additions = sum(file.additions for file in files)
    deletions = sum(file.deletions for file in files)
    return CommitDelta(
        sha=sha,
        timestamp=timestamp,
        author_name=author_name or None,
        author_email=author_email or None,
        message=message,
        additions=additions,
        deletions=deletions,
        files=tuple(files),
    )


def parse_numstat_output(output: str) -> list[CommitDelta]:
    """Parse raw `git log --numstat` output into normalized commit records."""

    if not output.strip():
        return []

    commits: list[CommitDelta] = []
    current_header: dict[str, object] | None = None
    current_files: list[FileDelta] = []

    for line in output.splitlines():
        if not line:
            continue

        if _looks_like_commit_header(line):
            if current_header is not None:
                commits.append(
                    _build_commit_delta(
                        sha=current_header["sha"],
                        timestamp=current_header["timestamp"],
                        author_name=current_header["author_name"],
                        author_email=current_header["author_email"],
                        message=current_header["message"],
                        files=current_files,
                    )
                )

            sha, epoch_text, author_name, author_email, message = line.split("\x1f", 4)
            current_header = {
                "sha": sha,
                "timestamp": datetime.fromtimestamp(int(epoch_text), tz=timezone.utc),
                "author_name": author_name,
                "author_email": author_email,
                "message": message,
            }
            current_files = []
            continue

        if current_header is None:
            raise ValueError(f"numstat output does not start with a commit header: {line!r}")

        current_files.append(_parse_numstat_row(line))

    if current_header is not None:
        commits.append(
            _build_commit_delta(
                sha=current_header["sha"],
                timestamp=current_header["timestamp"],
                author_name=current_header["author_name"],
                author_email=current_header["author_email"],
                message=current_header["message"],
                files=current_files,
            )
        )

    return commits


def classify_project(commits: Sequence[CommitDelta]) -> ProjectSummary:
    """Aggregate commit-level records into project totals and module stats."""

    module_totals: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])

    for commit in commits:
        modules_touched: set[str] = set()
        for file_delta in commit.files:
            modules_touched.add(file_delta.module)
            bucket = module_totals[file_delta.module]
            bucket[1] += file_delta.additions
            bucket[2] += file_delta.deletions

        for module in modules_touched:
            module_totals[module][0] += 1

    module_stats = [
        ModuleStats(module=module, commit_count=counts[0], additions=counts[1], deletions=counts[2])
        for module, counts in sorted(module_totals.items())
        if counts[1] != 0 or counts[2] != 0
    ]

    total_additions = sum(commit.additions for commit in commits)
    total_deletions = sum(commit.deletions for commit in commits)

    return ProjectSummary(
        commit_count=len(commits),
        additions=total_additions,
        deletions=total_deletions,
        modules=module_stats,
    )


@overload
def collect_commit_deltas(request: AnalysisRequest) -> GitHistoryResult:
    ...


@overload
def collect_commit_deltas(
    request: str | Path,
    days: int,
    cutoff: datetime | None = ...,
) -> GitHistoryResult:
    ...


def collect_commit_deltas(
    request: AnalysisRequest | str | Path,
    days: int | None = None,
    cutoff: datetime | None = None,
) -> GitHistoryResult:
    """Collect commits inside the requested window and return a parsed result."""

    if isinstance(request, AnalysisRequest):
        repository_path = Path(request.repository_path)
        day_window = request.days
        request_cutoff = request.cutoff if request.cutoff is not None else cutoff
        if days is not None and days != request.days:
            raise ValueError("days does not match the provided AnalysisRequest")
    else:
        if days is None:
            raise TypeError("days must be provided when request is not an AnalysisRequest")
        repository_path = Path(request)
        day_window = days
        request_cutoff = cutoff

    _validate_day_window(day_window)
    _validate_repository_path(repository_path)

    resolved_cutoff = _normalize_cutoff(request_cutoff)
    window_start = resolved_cutoff - timedelta(days=day_window)

    commits = parse_numstat_output(_run_git_log(repository_path, since=window_start))
    selected_commits = [
        commit
        for commit in commits
        if window_start <= commit.timestamp <= resolved_cutoff
    ]
    summary = classify_project(selected_commits)
    return GitHistoryResult(
        selected_commits,
        repository_path=repository_path,
        days=day_window,
        cutoff=resolved_cutoff,
        window_start=window_start,
        summary=summary,
    )
