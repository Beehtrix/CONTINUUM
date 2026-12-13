"""An adapter that overrides nothing but the required methods (issue #2477).

`spawn_subagent`, `complete_subagent` and `compact_context` are optional on
`AgentAdapter`: each has a no-op default so a framework adapter that only
implements `step` still works. These tests call all three through a minimal
subclass and pin them as no-ops rather than abstract methods.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from continuum.adapters.base import AgentAdapter
from continuum.models import SemanticState, StateCheckpoint
from continuum.recovery.engine import RecoveryDecision


class MinimalAdapter(AgentAdapter):
    """Implements the four abstract methods, and none of the lifecycle ones."""

    def capture_state(
        self,
        run_id: str,
        state: SemanticState,
        *,
        environment: Any = None,
        reason: str = "",
    ) -> StateCheckpoint:
        return StateCheckpoint(run_id=run_id, state=state, reason=reason)

    def restore_state(self, run_id: str, *, replay: bool = True) -> SemanticState:
        return SemanticState(run_id=run_id, source_sequence=1)

    def intercept_action(
        self,
        run_id: str,
        action_type: str,
        action_fn: Callable[[], Any],
        arguments: Mapping[str, Any] | None = None,
        **kwargs: Any,
    ) -> Any:
        return action_fn()

    def resume(
        self,
        run_id: str,
        *,
        current_environment: Any = None,
        expected_model: str | None = None,
        replay: bool = True,
    ) -> RecoveryDecision:
        return RecoveryDecision(run_id=run_id)


def test_lifecycle_defaults_are_no_ops() -> None:
    adapter = MinimalAdapter()
    # None of these is abstract, and none of them raises or returns a value.
    assert adapter.spawn_subagent("run_p", "run_c", "write the tests") is None
    assert adapter.complete_subagent("run_p", "run_c") is None
    assert (
        adapter.complete_subagent("run_p", "run_c", success=False, result_summary="failed") is None
    )
    assert adapter.compact_context("run_p", retained_events=10, compacted_events=40) is None
    assert (
        adapter.compact_context("run_p", retained_events=0, compacted_events=5, summary="trimmed")
        is None
    )


def test_lifecycle_methods_are_overridable_not_required() -> None:
    # The three names are on the class, and not in its abstract set.
    assert not {"spawn_subagent", "complete_subagent", "compact_context"} & set(
        AgentAdapter.__abstractmethods__
    )
