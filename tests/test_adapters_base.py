"""The no-op lifecycle defaults on AgentAdapter (issue #2477).

An adapter author who implements only the four abstract methods must get a
working adapter: subagent and compaction lifecycle calls are optional, and the
base class answers them with a no-op instead of raising.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

import pytest

from continuum.adapters import AgentAdapter
from continuum.models import SemanticState


class StepOnlyAdapter(AgentAdapter):
    """The smallest adapter the interface allows: no lifecycle overrides."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[Any, ...]]] = []

    def capture_state(self, run_id: str, state: SemanticState, **kwargs: Any) -> SemanticState:
        self.calls.append(("capture_state", (run_id,)))
        return state

    def restore_state(self, run_id: str, *, replay: bool = True) -> SemanticState:
        self.calls.append(("restore_state", (run_id,)))
        raise NotImplementedError

    def intercept_action(
        self,
        run_id: str,
        action_type: str,
        action_fn: Callable[[], Any],
        arguments: Mapping[str, Any] | None = None,
        *,
        volatile: Sequence[str] = (),
        scoped_to_run: bool = True,
        dep_scope: str | None = None,
    ) -> Any:
        self.calls.append(("intercept_action", (run_id, action_type)))
        return action_fn()

    def resume(
        self,
        run_id: str,
        *,
        current_environment: Any = None,
        expected_model: str | None = None,
    ) -> Any:
        self.calls.append(("resume", (run_id,)))
        raise NotImplementedError


@pytest.fixture
def adapter() -> StepOnlyAdapter:
    return StepOnlyAdapter()


def test_an_adapter_with_only_the_abstract_methods_can_be_built(adapter: StepOnlyAdapter) -> None:
    # Nothing in the interface forces an adapter to know about subagents or compaction.
    assert isinstance(adapter, AgentAdapter)


def test_spawn_subagent_default_does_nothing(adapter: StepOnlyAdapter) -> None:
    assert adapter.spawn_subagent("parent", "child", "read the logs") is None
    # The default records no event and calls none of the adapter's own methods.
    assert adapter.calls == []


def test_complete_subagent_default_does_nothing(adapter: StepOnlyAdapter) -> None:
    assert adapter.complete_subagent("parent", "child") is None
    assert (
        adapter.complete_subagent("parent", "child", success=False, result_summary="boom") is None
    )
    assert adapter.calls == []


def test_compact_context_default_does_nothing(adapter: StepOnlyAdapter) -> None:
    assert adapter.compact_context("run_1", retained_events=10, compacted_events=40) is None
    assert (
        adapter.compact_context(
            "run_1", retained_events=0, compacted_events=3, summary="trimmed the tool output"
        )
        is None
    )
    assert adapter.calls == []


def test_the_defaults_are_overridable_without_touching_the_rest(adapter: StepOnlyAdapter) -> None:
    seen: list[tuple[str, str]] = []

    class Recording(StepOnlyAdapter):
        def spawn_subagent(
            self, parent_run_id: str, subagent_run_id: str, task_description: str
        ) -> None:
            seen.append((parent_run_id, subagent_run_id))

        def compact_context(
            self,
            run_id: str,
            *,
            retained_events: int,
            compacted_events: int,
            summary: str | None = None,
        ) -> None:
            seen.append((run_id, f"{retained_events}/{compacted_events}"))

    recording = Recording()
    recording.spawn_subagent("p", "c", "task")
    recording.compact_context("p", retained_events=2, compacted_events=8)
    assert seen == [("p", "c"), ("p", "2/8")]
    # A subclass that overrides two of the three keeps the third as a no-op.
    assert recording.complete_subagent("p", "c") is None
