"""Tests for `installation/install.sh`."""

from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

pytestmark = pytest.mark.skip_on_windows(reason="install.sh is POSIX-only")

REPO_ROOT = Path(__file__).resolve().parents[2]
INSTALL_SH = REPO_ROOT / "installation" / "install.sh"


def _sh() -> str:
    sh = shutil.which("sh")
    assert sh is not None, "sh missing"
    return sh


def test_install_sh_dry_run_runs_and_exits_zero() -> None:
    result = subprocess.run(  # noqa: S603
        [
            _sh(),
            str(INSTALL_SH),
            "--dry-run",
            "--version",
            "9.9.9",
            "--triple",
            "x86_64-unknown-linux-gnu",
        ],
        check=False,
        capture_output=True,
        text=True,
        env={**os.environ, "TOOLR_REPO": "s0undt3ch/ToolR"},
    )
    assert result.returncode == 0, result.stderr
    assert "version: 9.9.9" in result.stderr
    assert "triple:  x86_64-unknown-linux-gnu" in result.stderr


def test_install_sh_detects_host_triple_on_dry_run() -> None:
    result = subprocess.run(  # noqa: S603
        [_sh(), str(INSTALL_SH), "--dry-run", "--version", "0.0.0"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    # Auto-detected triple includes a known suffix.
    assert any(
        triple_fragment in result.stderr
        for triple_fragment in (
            "apple-darwin",
            "unknown-linux-musl",
        )
    ), result.stderr


@pytest.fixture
def fake_darwin_x86_64(tmp_path: Path) -> Callable[[str], dict[str, str]]:
    """Return an env whose `uname` reports Darwin x86_64 and whose `sysctl` runs the given body."""

    def make(sysctl: str) -> dict[str, str]:
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir(exist_ok=True)
        for name, body in (
            ("uname", 'case "$1" in -s) echo Darwin ;; -m) echo x86_64 ;; esac'),
            ("sysctl", sysctl),
        ):
            stub = bin_dir / name
            stub.write_text(f"#!/bin/sh\n{body}\n")
            stub.chmod(0o755)
        return {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}

    return make


def _dry_run_detected(env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        [_sh(), str(INSTALL_SH), "--dry-run", "--version", "0.0.0"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )


# Intel hardware lacks the `hw.optional.arm64` key, so sysctl fails there.
@pytest.mark.parametrize("sysctl", ["echo 0", "echo 'unknown oid' >&2; exit 1"])
def test_install_sh_rejects_intel_macos(
    fake_darwin_x86_64: Callable[[str], dict[str, str]],
    sysctl: str,
) -> None:
    result = _dry_run_detected(fake_darwin_x86_64(sysctl))
    assert result.returncode != 0
    assert "Intel macOS is not supported" in result.stderr


def test_install_sh_picks_apple_silicon_under_rosetta(
    fake_darwin_x86_64: Callable[[str], dict[str, str]],
) -> None:
    result = _dry_run_detected(fake_darwin_x86_64("echo 1"))
    assert result.returncode == 0, result.stderr
    assert "triple:  aarch64-apple-darwin" in result.stderr
