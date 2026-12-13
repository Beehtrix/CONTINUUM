"""The read-only storage view behind a rewind preview (issue #2474).

`_compute_rewind_impact` hands the recovery engine a `Storage` that shows the
history only up to the checkpoint being previewed. This file pins that wrapper
directly: the reads it forwards, the writes it refuses, and the cap it applies.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from continuum.checkpoint.diff import _RewindPreviewStorageView
from continuum.events import EventType
from continuum.models import Goal, Progress, Run, SemanticState, StateCheckpoint
from continuum.storage import SQLiteStorage
from continuum.storage.base import RunNotFound


def _state(sequence: int, completed: int) -> SemanticState:
    return SemanticState(
        run_id="run_1",
        goal=Goal(description="ship the thing"),
        progress=Progress(total=100, completed=completed),
        source_sequence=sequence,
    )


@pytest.fixture
def store(tmp_path: Path) -> SQLiteStorage:
    storage = SQLiteStorage(str(tmp_path / "preview.db"))
    storage.create_run(Run(run_id="run_1", goal="ship the thing"))
    for word in ("one", "two", "three"):
        storage.append_event("run_1", EventType.RUN_STARTED, {"goal": word})
    storage.put_version(_state(1, 10))
    storage.put_version(_state(3, 30))
    storage.put_checkpoint(StateCheckpoint(run_id="run_1", version=0, state=_state(1, 10)))
    storage.put_checkpoint(StateCheckpoint(run_id="run_1", version=1, state=_state(3, 30)))
    yield storage
    storage.close()


@pytest.fixture
def target(store: SQLiteStorage) -> StateCheckpoint:
    # The first checkpoint: history stops at sequence 1.
    return store.list_checkpoints("run_1")[0]


@pytest.fixture
def view(store: SQLiteStorage, target: StateCheckpoint) -> _RewindPreviewStorageView:
    return _RewindPreviewStorageView(store, "run_1", target)


def test_reads_are_forwarded(view: _RewindPreviewStorageView, store: SQLiteStorage) -> None:
    run = store.get_run("run_1")
    assert view.get_run("run_1") == run
    assert view.get_active_run() == run
    assert list(view.list_runs()) == [run]
    assert view.close() is None


def test_another_run_is_not_found(view: _RewindPreviewStorageView) -> None:
    with pytest.raises(RunNotFound):
        view.get_run("run_2")


def test_history_stops_at_the_target_checkpoint(
    view: _RewindPreviewStorageView, store: SQLiteStorage
) -> None:
    assert view.last_sequence("run_1") == 1
    assert len(view.read_events("run_1")) == 1
    # An explicit upto above the cap is still capped; below it is honoured.
    assert len(view.read_events("run_1", upto=99)) == 1
    assert len(view.read_events("run_1", upto=0)) == 0
    # Archived history is forwarded with the same cap: nothing was compacted here,
    # so it matches the inner store asked for the capped sequence.
    assert list(view.read_archived_events("run_1", upto=99)) == list(
        store.read_archived_events("run_1", upto=1)
    )
    # The inner store is untouched by the projection.
    assert len(store.read_events("run_1")) == 3


def test_versions_stop_at_the_target_checkpoint(view: _RewindPreviewStorageView) -> None:
    assert view.list_versions("run_1") == [0]
    assert view.latest_version("run_1").progress.completed == 10
    assert view.latest_version("run_2") is None
    assert view.get_version("run_1", 0).progress.completed == 10


def test_checkpoints_stop_at_the_target_checkpoint(
    view: _RewindPreviewStorageView, target: StateCheckpoint
) -> None:
    assert [cp.version for cp in view.list_checkpoints("run_1")] == [0]
    assert view.latest_checkpoint("run_1") == target
    assert view.get_checkpoint(target.checkpoint_id) == target


def test_integrity_and_read_only_writes(view: _RewindPreviewStorageView) -> None:
    assert view.verify_events("run_1").ok is True

    with pytest.raises(NotImplementedError):
        view.create_run(Run(run_id="run_2", goal="another"))
    with pytest.raises(NotImplementedError):
        view.create_run_started(Run(run_id="run_3", goal="another"))
    with pytest.raises(NotImplementedError):
        view.update_run(Run(run_id="run_1", goal="changed"))
    with pytest.raises(NotImplementedError):
        view.append_event("run_1", EventType.RUN_STARTED, {})
    with pytest.raises(NotImplementedError):
        view.put_version(_state(9, 90))
    with pytest.raises(NotImplementedError):
        view.put_checkpoint(StateCheckpoint(run_id="run_1", state=_state(9, 90)))
    with pytest.raises(NotImplementedError):
        view.delete_checkpoint("checkpoint_x")
