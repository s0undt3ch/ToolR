"""Tests for the `pipeline-gate` composite action."""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.workflows.conftest import StepRunner
from tests.workflows.conftest import action_step_script

REPO_ROOT = Path(__file__).resolve().parents[2]
ACTION_YML = REPO_ROOT / ".github" / "actions" / "pipeline-gate" / "action.yml"

pytestmark = [
    pytest.mark.skip_on_windows(reason="the gate runs under bash on ubuntu-latest only"),
    pytest.mark.skipif(shutil.which("jq") is None, reason="jq not available"),
]


def _needs(**results: str) -> str:
    return json.dumps({job: {"result": result} for job, result in results.items()})


@pytest.mark.parametrize("result", ["success", "skipped"])
def test_gate_passes(bash_step: Callable[[str], StepRunner], tmp_path: Path, result: str) -> None:
    run = bash_step(action_step_script(ACTION_YML, "gate"))
    completed = run(tmp_path, {"NEEDS_JSON": _needs(build="success", test=result)})
    assert completed.returncode == 0, completed.stderr


@pytest.mark.parametrize("result", ["failure", "cancelled", "abandoned", "something-new"])
def test_gate_fails(bash_step: Callable[[str], StepRunner], tmp_path: Path, result: str) -> None:
    run = bash_step(action_step_script(ACTION_YML, "gate"))
    completed = run(tmp_path, {"NEEDS_JSON": _needs(build="success", test=result)})
    assert completed.returncode == 1
    assert f"test: {result}" in completed.stdout
