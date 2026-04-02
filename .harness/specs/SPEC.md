# Canonical Spec


## PROP-20260402-043934: The intent is to develop a command-line interface (CLI) tool that parses Git commit history and summarizes change activity for each module, using weather metaphors (e.g., "stormy", "calm") to describe the activity level. The goal is to provide developers with an intuitive overview of activity across code modules.

- **Type**: semantic_change
- **Intent**: git-weather-forecast-cli
- **Semantic change**: Yes
- **Approved by**: human at 2026-04-02T04:39:40.501089+00:00
- **Must preserve**: Weather metaphor classification, module-level change statistics, CLI interface, rich terminal dashboard, JSON report output, support for Python 3.11+, integration with git log via subprocess, use of click and rich libraries, pytest support, codeweather/ package structure
- **Non-goals**: GUI application, web-based reporting, integration with other VCS systems, advanced predictive analytics

Start with directory-based module detection for simplicity, with the option to expand to user-defined module configurations in the future. Define a fixed set of weather metaphors mapped to quantitative thresholds (e.g., number of commits, lines changed) and document these mappings clearly. Initially focus on code changes, with the option to filter by file type or change category in later versions. Provide plain-text output with optional color coding for clarity, and consider export options based on user feedback.
