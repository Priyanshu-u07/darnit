"""Each pass_history entry records how the execution rule weighed its step (#505).

The orchestrator computes a step's effective set, authority, and disposition
for every step it runs. These tests pin that it also records them, so a
reader of pass_history (``darnit audit --trace``, the corpus runner) does not
have to re-derive them.
"""

from __future__ import annotations

import pytest

from darnit.config.framework_schema import HandlerInvocation
from darnit.sieve.handler_registry import HandlerResult, HandlerResultStatus, get_sieve_handler_registry
from darnit.sieve.models import (
    CheckContext,
    ControlSpec,
    PassAttempt,
    PassOutcome,
    PassResult,
    SieveResult,
    VerificationPhase,
)
from darnit.sieve.orchestrator import SieveOrchestrator


def _control(control_id: str, invocations: list[HandlerInvocation]) -> ControlSpec:
    return ControlSpec(
        control_id=control_id,
        level=1,
        domain="TEST",
        name="Test",
        description="Test",
        metadata={"handler_invocations": invocations},
    )


def _ctx(project_context: dict | None = None) -> CheckContext:
    return CheckContext(
        owner="test",
        repo="repo",
        local_path="/tmp",
        default_branch="main",
        control_id="test",
        project_context=project_context or {},
    )


def _register(
    name: str, status: HandlerResultStatus, ceiling: set[str], phase: str = "deterministic", **kwargs
) -> None:
    def handler(config, context):
        return HandlerResult(status=status, message=f"{name} says {status.value}", **kwargs)

    get_sieve_handler_registry().register(name, phase, handler, ceiling=ceiling)


def _verify(control_id: str, *handlers: str, project_context: dict | None = None, **when) -> SieveResult:
    invocations = [HandlerInvocation(handler=h, when=when.get(h)) for h in handlers]
    return SieveOrchestrator().verify(_control(control_id, invocations), _ctx(project_context))


def _record(attempt: PassAttempt) -> tuple:
    return (attempt.step_index, attempt.effective_outcomes, attempt.concluded, attempt.authority)


class TestStepRecord:
    @pytest.mark.unit
    def test_concluding_step(self) -> None:
        _register("trace_exec_pass", HandlerResultStatus.PASS, {"pass", "fail"})
        result = _verify("TRACE-01", "trace_exec_pass")
        assert result.status == "PASS"
        assert [_record(a) for a in result.pass_history] == [(0, ["fail", "pass"], True, "dispositive")]

    @pytest.mark.unit
    def test_outcome_outside_the_effective_set_is_recorded_as_not_concluding(self) -> None:
        """A presence check that finds the file may not conclude PASS: evidence only, so suggestive."""
        _register("trace_presence_found", HandlerResultStatus.PASS, {"fail"})
        _register("trace_manual", HandlerResultStatus.INCONCLUSIVE, set(), phase="manual")
        result = _verify("TRACE-02", "trace_presence_found", "trace_manual")
        assert result.status == "WARN"
        assert [_record(a) for a in result.pass_history] == [
            (0, ["fail"], False, "suggestive"),
            (1, [], False, "suggestive"),
        ]

    @pytest.mark.unit
    def test_error_step_is_recorded_and_a_later_step_concludes(self) -> None:
        _register("trace_error", HandlerResultStatus.ERROR, {"pass", "fail"}, error_class="network")
        _register("trace_exec_fail", HandlerResultStatus.FAIL, {"pass", "fail"})
        result = _verify("TRACE-03", "trace_error", "trace_exec_fail")
        assert result.status == "FAIL"
        assert [a.result.outcome for a in result.pass_history] == [PassOutcome.ERROR, PassOutcome.FAIL]
        assert [_record(a) for a in result.pass_history] == [
            (0, ["fail", "pass"], False, "suggestive"),
            (1, ["fail", "pass"], True, "dispositive"),
        ]

    @pytest.mark.unit
    def test_handler_narrowing_to_suggestive_empties_the_effective_set(self) -> None:
        _register("trace_narrowed", HandlerResultStatus.PASS, {"pass", "fail"}, authority="suggestive")
        result = _verify("TRACE-04", "trace_narrowed")
        assert result.status == "WARN"
        assert [_record(a) for a in result.pass_history] == [(0, [], False, "suggestive")]

    @pytest.mark.unit
    def test_unregistered_step_is_recorded_as_suggestive_and_not_concluding(self) -> None:
        result = _verify("TRACE-05", "trace_not_registered_anywhere")
        assert result.status == "ERROR"
        assert [_record(a) for a in result.pass_history] == [(0, [], False, "suggestive")]

    @pytest.mark.unit
    def test_step_index_is_the_position_in_the_step_list_when_a_step_is_skipped(self) -> None:
        """A step whose ``when`` does not hold is not recorded; the next keeps its own index."""
        _register("trace_skipped", HandlerResultStatus.FAIL, {"pass", "fail"})
        _register("trace_after_skip", HandlerResultStatus.PASS, {"pass", "fail"})
        result = _verify(
            "TRACE-06",
            "trace_skipped",
            "trace_after_skip",
            project_context={"has_releases": False},
            trace_skipped={"has_releases": True},
        )
        assert result.status == "PASS"
        assert [a.step_index for a in result.pass_history] == [1]
        assert result.resolving_pass_index == 1


class TestSerialization:
    @pytest.mark.unit
    def test_pass_history_carries_the_step_record(self) -> None:
        _register("trace_serialized", HandlerResultStatus.FAIL, {"fail"})
        entry = _verify("TRACE-07", "trace_serialized").to_legacy_dict()["pass_history"][0]
        assert entry["step_index"] == 0
        assert entry["effective_outcomes"] == ["fail"]
        assert entry["concluded"] is True
        assert entry["authority"] == "dispositive"
        assert entry["result"]["outcome"] == "fail"

    @pytest.mark.unit
    def test_unset_step_record_keys_are_omitted_not_null(self) -> None:
        """A producer that did not apply the execution rule leaves the keys out (check-result contract rule 2)."""
        attempt = PassAttempt(
            phase=VerificationPhase.DETERMINISTIC,
            checks_performed=["handler:legacy"],
            result=PassResult(phase=VerificationPhase.DETERMINISTIC, outcome=PassOutcome.PASS, message="ok"),
        )
        result = SieveResult(control_id="TRACE-08", status="PASS", message="ok", level=1, pass_history=[attempt])
        entry = result.to_legacy_dict()["pass_history"][0]
        assert set(entry) == {"phase", "checks_performed", "result", "duration_ms"}
