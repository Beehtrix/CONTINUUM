"""The three unexercised arms of the observation pass (issue #2473).

A recorded-only observation (bytes, no digest) must read `recorded`; an event
that names no tool or no path must be dropped; and a non-`TOOL_COMPLETED` event
must be skipped before the file is ever opened.
"""

from __future__ import annotations

from pathlib import Path

from continuum.events import EventType
from continuum.models import Run
from continuum.recovery.observations import collect_observations, observation_status
from continuum.storage import SQLiteStorage


def test_bytes_without_a_digest_is_recorded(tmp_path: Path) -> None:
    seen = tmp_path / "seen.txt"
    seen.write_bytes(b"hello")
    assert observation_status(str(seen), None, 5) == "recorded"
    # The neighbour arms still speak up, so this is not a catch-all.
    assert observation_status(str(seen), None, 4) == "changed"
    assert observation_status(str(tmp_path / "gone.txt"), None, 5) == "missing"


def test_the_pass_skips_other_events_and_drops_a_malformed_one(tmp_path: Path) -> None:
    with SQLiteStorage(str(tmp_path / "obs.db")) as store:
        store.create_run(Run(run_id="run_o", goal="watch the file"))
        (tmp_path / "a.txt").write_bytes(b"hello")
        store.append_event(
            "run_o", EventType.TOOL_COMPLETED, {"tool": "write", "path": "a.txt", "bytes": 5}
        )
        # Not TOOL_COMPLETED: skipped by the loop's `continue` (line 190).
        store.append_event("run_o", EventType.WORK_ADDED, {"task_id": "t1", "description": "x"})
        # TOOL_COMPLETED with no path: dropped by _entry_from_event (line 124).
        store.append_event("run_o", EventType.TOOL_COMPLETED, {"tool": "write"})

        observations = collect_observations(store, "run_o", after_sequence=0, root=tmp_path)

    assert [(row["path"], row["status"]) for row in observations.rows] == [("a.txt", "recorded")]
    # Recorded is not drift: the file still matches what was logged.
    assert observations.drift == []
