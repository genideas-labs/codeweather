<!-- dokkaebi:generated -->
# AGENTS.md — codeweather

Follow the human's latest instruction first. Keep changes small. Read before editing. Ask when unsure.

## Project Snapshot
- Project: `codeweather`
- Language: Python (`python`)
- Manifest: `pyproject.toml`
- Build tool: `hatchling`
- Package manager: `pip`
- Test framework: `pytest`

## Repository Layout
- Source code lives in `codeweather/`
- Use these source roots only. Do not add new top-level packages.

## Entry Points
- `codeweather`: `codeweather.cli:main`

## Frameworks
- None detected

## Working Rules
- Read existing files before editing them.
- Preserve human instructions unless explicitly asked to replace them.
- Use the smallest safe change that satisfies the task.
- Verify with targeted tests and lint before claiming completion.
- Refresh generated files only when the marker is present.

## Coding Conventions
- Preserve the repository's existing style and naming.
- Keep diffs small, targeted, and reviewable.
- Add or update tests with every behavior change.
- Reuse existing modules and utilities before adding abstractions.

Language-specific conventions:
- Style: PEP 8, 120 char line limit
- Type hints: required on all public APIs
- Imports: `from __future__ import annotations` at top
- Packaging: pyproject.toml (PEP 621)
- Test: pytest with fixtures
- Lint/format: ruff

## Testing
- Test directory: `tests/`
- Test framework: `pytest`
- Run targeted tests first, then the broader suite.
- Cover new behavior with tests before handoff.
- Suggested checks: `pytest -q` and `ruff check .`

## Commands
- `uv venv`
- `uv pip install -e '.[dev]'`
- `pytest`
- `dokkaebi scan`
- `dokkaebi intake <requirements-file>`
- `dokkaebi reconcile`

## Update Policy
- Generated files include the `<!-- dokkaebi:generated -->` marker.
- Dokkaebi may refresh these files during `scan` when the marker is present.
- Remove the marker to opt out of future refreshes.
