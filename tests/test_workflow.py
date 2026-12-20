# SPDX-License-Identifier: GPL-3.0-or-later
"""The release workflow: pinned actions, tests on three systems, no uploads, read-only."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = yaml.safe_load((ROOT / ".github/workflows/publica.yml").read_text(encoding="utf-8"))
JOBS = WORKFLOW["jobs"]


def _needs(job: str) -> set[str]:
    needs = JOBS[job].get("needs", [])
    return {needs} if isinstance(needs, str) else set(needs)


def _steps(job: str) -> list[dict]:
    return JOBS[job]["steps"]


def test_every_action_is_pinned_to_a_commit():
    for name in JOBS:
        for step in _steps(name):
            if "uses" in step:
                assert re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", step["uses"]), step["uses"]


def test_runs_only_for_version_tags():
    trigger = WORKFLOW.get("on", WORKFLOW.get(True))  # YAML 1.1 reads a bare `on` as True
    assert trigger == {"push": {"tags": ["v*"]}}


def test_build_waits_for_tests_and_scanners():
    assert set(JOBS) == {"pruebas", "escaneres", "construccion"}
    assert _needs("construccion") == {"pruebas", "escaneres"}


def test_nothing_is_uploaded_and_permissions_are_read_only():
    assert WORKFLOW["permissions"] == {"contents": "read"}
    for name, job in JOBS.items():
        assert "permissions" not in job and "environment" not in job, name
        for step in _steps(name):
            assert "pypi-publish" not in step.get("uses", ""), name
            assert "upload-artifact" not in step.get("uses", ""), name


def test_tests_run_on_three_systems_and_both_ends_of_python():
    matrix = JOBS["pruebas"]["strategy"]["matrix"]
    assert set(matrix["os"]) == {"ubuntu-latest", "windows-latest", "macos-latest"}
    assert set(matrix["python"]) == {"3.11", "3.14"}


def test_build_stops_when_the_tag_and_version_differ():
    runs = " ".join(s.get("run", "") for s in _steps("construccion"))
    assert "GITHUB_REF_NAME" in runs and "pyproject.toml" in runs
    assert "${{" not in runs  # the tag reaches the shell as an env var, never pasted into code


def test_checkout_does_not_keep_the_token():
    for name in JOBS:
        for step in _steps(name):
            if step.get("uses", "").startswith("actions/checkout@"):
                assert step["with"]["persist-credentials"] is False, name
