"""The two module entry points (issue #2471).

``python -m continuum`` is the shortest form a reader reaches for after
``pip install``, and the one that works with the source on ``PYTHONPATH`` and no
console script installed. ``python -m continuum.cli`` predates it and must keep
working. Both are executed in a child interpreter, so coverage cannot see the
``__main__`` modules themselves; the behaviour they enable is asserted here.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def _run_module(*argv: str) -> subprocess.CompletedProcess[str]:
    # PYTHONPATH makes the child import continuum from src/ rather than an
    # installed copy; the rest of the environment is inherited so the
    # interpreter can start on every platform.
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")}
    return subprocess.run(
        [sys.executable, "-m", *argv],
        env=env,
        capture_output=True,
        text=True,
    )


def test_the_package_runs_as_a_module() -> None:
    """`python -m continuum` prints the version and exits 0."""
    result = _run_module("continuum", "--version")

    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith("continuum ")
    assert "No module named" not in result.stderr


def test_the_cli_package_still_runs_as_a_module() -> None:
    """The older, longer form keeps working unchanged."""
    result = _run_module("continuum.cli", "--version")

    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith("continuum ")


def test_the_package_entry_point_reports_a_usage_error() -> None:
    """An unknown command exits non-zero through the same dispatch, not a traceback."""
    result = _run_module("continuum", "no-such-command")

    assert result.returncode != 0
    assert "Traceback" not in result.stderr
