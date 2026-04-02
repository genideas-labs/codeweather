"""Module-level aggregation helpers for parsed git history."""

from __future__ import annotations

from collections import defaultdict
from typing import Sequence

from codeweather.git_history import CommitDelta, ModuleStats

__all__ = ["aggregate_module_stats"]


def _module_totals_for_commit(commit: CommitDelta) -> tuple[set[str], dict[str, tuple[int, int]]]:
    """Return the modules touched by a commit and per-module line totals."""

    modules_touched: set[str] = set()
    module_totals: dict[str, list[int]] = {}

    for file_delta in commit.files:
        module = file_delta.module
        modules_touched.add(module)
        bucket = module_totals.setdefault(module, [0, 0])
        bucket[0] += file_delta.additions
        bucket[1] += file_delta.deletions

    return modules_touched, {module: (totals[0], totals[1]) for module, totals in module_totals.items()}


def aggregate_module_stats(commits: Sequence[CommitDelta]) -> list[ModuleStats]:
    """Aggregate commit history into sorted per-module change statistics."""

    module_totals: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])

    for commit in commits:
        modules_touched, per_commit_totals = _module_totals_for_commit(commit)

        for module, (additions, deletions) in per_commit_totals.items():
            bucket = module_totals[module]
            bucket[1] += additions
            bucket[2] += deletions

        for module in modules_touched:
            module_totals[module][0] += 1

    return [
        ModuleStats(module=module, commit_count=counts[0], additions=counts[1], deletions=counts[2])
        for module, counts in sorted(module_totals.items())
        if counts[1] != 0 or counts[2] != 0
    ]
