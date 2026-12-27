"""Tests for the `run-full-ci` decision in ``toolr ci generate-build-matrix``."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from toolr.testing import make_context

from tools.ci import FULL_BUILD_LABEL
from tools.ci import Workflow
from tools.ci import _run_full_ci
from tools.ci import generate_build_matrix

from tests._git import Git

PrRepoFactory = Callable[..., tuple[Path, dict[str, str]]]
EventFactory = Callable[..., None]

TOOLR_PY_PYPROJECT = '[project]\nname = "toolr-py"\nrequires-python = ">=3.11,<3.14"\n'
TEST_PYTHONS = ["3.11", "3.12", "3.13"]


@pytest.fixture
def pr_repo(tmp_path: Path, git: Git) -> PrRepoFactory:
    """Factory: a git repo with a base commit and a head commit changing `changed`."""

    def factory(changed: list[str]) -> tuple[Path, dict[str, str]]:
        repo = git.make_repo(
            tmp_path / "repo",
            files={"README.md": "base\n", "crates/toolr-py/pyproject.toml": TOOLR_PY_PYPROJECT},
        )
        base = git(repo, "rev-parse", "HEAD").strip()
        for name in changed:
            path = repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("head\n")
        if changed:
            git(repo, "add", "--", *changed)
        git(repo, "commit", "-q", "--allow-empty", "-m", "head")
        head = git(repo, "rev-parse", "HEAD").strip()
        return repo, {"base": base, "head": head}

    return factory


@pytest.fixture
def pr_event(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> EventFactory:
    """Factory: point the GitHub env vars at a `pull_request` event payload."""

    def factory(
        shas: dict[str, str] | None = None,
        labels: tuple[str, ...] = (),
        event_name: str = "pull_request",
    ) -> None:
        pr: dict[str, object] = {"labels": [{"name": label} for label in labels]}
        for side, sha in (shas or {}).items():
            pr[side] = {"sha": sha}
        event_path = tmp_path / "event.json"
        event_path.write_text(json.dumps({"pull_request": pr}))
        monkeypatch.setenv("GITHUB_EVENT_NAME", event_name)
        monkeypatch.setenv("GITHUB_EVENT_PATH", str(event_path))

    return factory


@pytest.mark.parametrize(
    "changed",
    [
        pytest.param(["specs/2026-11-06-foo-design.md"], id="specs"),
        pytest.param(
            [
                "specs/archive/2026/2026-11-06-empty-xdg-data-home-plan.md",
                "specs/archive/2026/2026-11-06-group-binding-forms-plan.md",
            ],
            id="specs-archive-pr-697",
        ),
        pytest.param([".claude/skills/monitor-pr/SKILL.md"], id="claude-dir"),
        pytest.param(
            ["CLAUDE.md", "SECURITY.md", "renovate.json5", "typos.toml", ".rumdl.toml"],
            id="inert-files",
        ),
    ],
)
def test_inert_only_pr_skips_full_ci(
    pr_repo: PrRepoFactory, pr_event: EventFactory, changed: list[str]
) -> None:
    repo, shas = pr_repo(changed)
    pr_event(shas)
    run, reason = _run_full_ci(make_context(repo))
    assert run is False
    assert FULL_BUILD_LABEL in reason


@pytest.mark.parametrize(
    "changed",
    [
        pytest.param(["specs/foo.md", "tools/ci.py"], id="specs-plus-code"),
        pytest.param(["README.md"], id="readme-is-wheel-metadata"),
        pytest.param(["docs/CLAUDE.md"], id="inert-name-in-other-dir"),
        pytest.param(["specsheet.md"], id="prefix-without-slash"),
        pytest.param([], id="empty-diff"),
    ],
)
def test_pr_touching_built_paths_runs_full_ci(
    pr_repo: PrRepoFactory, pr_event: EventFactory, changed: list[str]
) -> None:
    repo, shas = pr_repo(changed)
    pr_event(shas)
    run, _ = _run_full_ci(make_context(repo))
    assert run is True


def test_full_build_label_forces_full_ci(pr_repo: PrRepoFactory, pr_event: EventFactory) -> None:
    repo, shas = pr_repo(["specs/foo.md"])
    pr_event(shas, labels=(FULL_BUILD_LABEL,))
    run, reason = _run_full_ci(make_context(repo))
    assert run is True
    assert FULL_BUILD_LABEL in reason


def test_push_runs_full_ci(pr_repo: PrRepoFactory, pr_event: EventFactory) -> None:
    repo, shas = pr_repo(["specs/foo.md"])
    pr_event(shas, event_name="push")
    run, reason = _run_full_ci(make_context(repo))
    assert run is True
    assert "push" in reason


@pytest.mark.parametrize("missing", ["base", "head"])
def test_missing_sha_fails_open(
    pr_repo: PrRepoFactory, pr_event: EventFactory, missing: str
) -> None:
    repo, shas = pr_repo(["specs/foo.md"])
    del shas[missing]
    pr_event(shas)
    run, _ = _run_full_ci(make_context(repo))
    assert run is True


def test_unknown_sha_fails_open(pr_repo: PrRepoFactory, pr_event: EventFactory) -> None:
    repo, shas = pr_repo(["specs/foo.md"])
    pr_event({"base": shas["base"], "head": "0" * 40})
    run, reason = _run_full_ci(make_context(repo))
    assert run is True
    assert "couldn't list" in reason


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param("[]", id="not-an-object"),
        pytest.param("{not json", id="invalid-json"),
        pytest.param(None, id="missing-file"),
    ],
)
def test_unreadable_event_payload_fails_open(
    pr_repo: PrRepoFactory,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    payload: str | None,
) -> None:
    repo, _ = pr_repo(["specs/foo.md"])
    event_path = tmp_path / "event.json"
    if payload is not None:
        event_path.write_text(payload)
    monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event_path))
    run, _ = _run_full_ci(make_context(repo))
    assert run is True


def test_unset_event_path_fails_open(
    pr_repo: PrRepoFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, _ = pr_repo(["specs/foo.md"])
    monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
    monkeypatch.delenv("GITHUB_EVENT_PATH", raising=False)
    run, _ = _run_full_ci(make_context(repo))
    assert run is True


def test_generate_build_matrix_emits_run_full_ci(
    pr_repo: PrRepoFactory,
    pr_event: EventFactory,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo, shas = pr_repo(["specs/foo.md"])
    pr_event(shas)
    output = tmp_path / "github_output"
    summary = tmp_path / "step_summary"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))

    generate_build_matrix(make_context(repo))

    assert "run-full-ci=false\n" in output.read_text()
    assert "Full CI: `false`" in summary.read_text()


@pytest.mark.parametrize(
    ("event_name", "ref", "windows", "macos"),
    [
        pytest.param("pull_request", "", ["3.14"], ["3.13"], id="pr"),
        pytest.param("push", "refs/heads/main", TEST_PYTHONS, ["3.13"], id="push-main"),
    ],
)
def test_generate_build_matrix_narrow_pythons(
    pr_repo: PrRepoFactory,
    pr_event: EventFactory,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    event_name: str,
    ref: str,
    windows: list[str],
    macos: list[str],
) -> None:
    repo, shas = pr_repo(["tools/ci.py"])
    pr_event(shas, event_name=event_name)
    monkeypatch.setenv("GITHUB_REF", ref)
    output = tmp_path / "github_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "step_summary"))

    generate_build_matrix(make_context(repo))

    lines = output.read_text().splitlines()
    assert f"test-pythons-windows={json.dumps(windows)}" in lines
    assert f"test-pythons-narrow={json.dumps(macos)}" in lines


@pytest.mark.parametrize(
    ("event_name", "labels", "workflow"),
    [
        pytest.param("pull_request", (FULL_BUILD_LABEL,), None, id="full-build-pr"),
        pytest.param("push", (), Workflow.RELEASE, id="forced-release-on-main"),
    ],
)
def test_generate_build_matrix_full_macos_pythons(
    pr_repo: PrRepoFactory,
    pr_event: EventFactory,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    event_name: str,
    labels: tuple[str, ...],
    workflow: Workflow | None,
) -> None:
    repo, shas = pr_repo(["tools/ci.py"])
    pr_event(shas, labels=labels, event_name=event_name)
    monkeypatch.setenv("GITHUB_REF", "refs/heads/main")
    output = tmp_path / "github_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "step_summary"))

    generate_build_matrix(make_context(repo), workflow)

    assert f"test-pythons-narrow={json.dumps(TEST_PYTHONS)}" in output.read_text().splitlines()


@pytest.mark.parametrize(
    ("event_name", "ref", "labels", "expected"),
    [
        pytest.param("pull_request", "", (), "false", id="pr"),
        pytest.param("pull_request", "", (FULL_BUILD_LABEL,), "true", id="full-build-pr"),
        pytest.param("push", "refs/heads/main", (), "true", id="push-main"),
    ],
)
def test_generate_build_matrix_macos_packaging(
    pr_repo: PrRepoFactory,
    pr_event: EventFactory,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    event_name: str,
    ref: str,
    labels: tuple[str, ...],
    expected: str,
) -> None:
    repo, shas = pr_repo(["tools/ci.py"])
    pr_event(shas, labels=labels, event_name=event_name)
    monkeypatch.setenv("GITHUB_REF", ref)
    output = tmp_path / "github_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "step_summary"))

    generate_build_matrix(make_context(repo))

    assert f"run-macos-packaging={expected}" in output.read_text().splitlines()
