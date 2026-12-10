"""``darnit audit --trace`` lists each step a check ran (#505)."""

from __future__ import annotations

import pytest

from darnit.cli import create_parser, format_results_text, format_step_trace


def _entry(index: int, handler: str, outcome: str, allowed: list[str], concluded: bool, authority: str) -> dict:
    return {
        "phase": "deterministic",
        "checks_performed": [f"handler:{handler}"],
        "result": {"outcome": outcome, "message": f"{handler} says {outcome}", "confidence": None},
        "duration_ms": 3,
        "step_index": index,
        "effective_outcomes": allowed,
        "concluded": concluded,
        "authority": authority,
    }


_RESULT = {
    "id": "OSPS-XX-01.01",
    "status": "FAIL",
    "details": "exec says fail",
    "level": 1,
    "pass_history": [
        _entry(0, "file_exists", "pass", ["fail"], False, "suggestive"),
        _entry(2, "exec", "fail", ["fail", "pass"], True, "dispositive"),
    ],
}


@pytest.mark.unit
def test_trace_lists_each_step_with_how_it_was_weighed() -> None:
    assert format_step_trace(_RESULT) == [
        "      step 0 file_exists: PASS, did not conclude (may conclude: FAIL; suggestive, 3 ms)"
        " - file_exists says pass",
        "      step 2 exec: FAIL, concluded (may conclude: FAIL, PASS; dispositive, 3 ms) - exec says fail",
    ]


@pytest.mark.unit
def test_trace_names_a_step_that_may_conclude_nothing() -> None:
    result = {**_RESULT, "pass_history": [_entry(0, "manual", "inconclusive", [], False, "suggestive")]}
    assert "(may conclude: nothing; suggestive, 3 ms)" in format_step_trace(result)[0]


@pytest.mark.unit
def test_trace_of_an_entry_without_the_step_record_reads_unknown() -> None:
    """An entry serialized before #505 has no step record: its position stands in for the index."""
    entry = _entry(0, "regex", "pass", [], False, "suggestive")
    for key in ("step_index", "effective_outcomes", "concluded", "authority"):
        del entry[key]
    assert format_step_trace({**_RESULT, "pass_history": [entry]}) == [
        "      step 0 regex: PASS, ? (may conclude: ?; ?, 3 ms) - regex says pass"
    ]


@pytest.mark.unit
def test_trace_of_a_result_without_steps() -> None:
    assert format_step_trace({"id": "X", "status": "N/A", "details": "excluded", "level": 1}) == [
        "      (no steps recorded)"
    ]


@pytest.mark.unit
def test_steps_follow_their_check_only_with_trace() -> None:
    plain = format_results_text([_RESULT], "openssf-baseline")
    traced = format_results_text([_RESULT], "openssf-baseline", trace=True)

    assert "step 0" not in plain
    lines = traced.splitlines()
    check = next(i for i, line in enumerate(lines) if "OSPS-XX-01.01: FAIL" in line)
    assert lines[check + 1].startswith("      step 0 file_exists:")
    assert lines[check + 2].startswith("      step 2 exec:")
    assert [line for line in lines if "step" not in line] == plain.splitlines()


@pytest.mark.unit
def test_audit_accepts_trace() -> None:
    assert create_parser().parse_args(["audit", "--trace", "."]).trace is True
    assert create_parser().parse_args(["audit", "."]).trace is False
