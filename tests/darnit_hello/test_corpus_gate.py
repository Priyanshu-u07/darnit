"""The false-PASS corpus gate for darnit-hello, the template plugin (framework-design.md 5.5).

Runs the hello controls against every fixture under ``corpus/`` with
``darnit.testing.corpus`` and fails on any false PASS by a step allowed to
conclude PASS. A plugin started from darnit-hello can start from this gate:
fixtures with a ``labels.toml`` each, and this file.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from darnit.core.discovery import get_implementation
from darnit.testing.corpus import (
    CorpusReport,
    coverage,
    fixture_dirs,
    framework_from_toml,
    gate,
    load_framework,
    run_corpus,
)

FRAMEWORK = "hello"
CORPUS_ROOT = Path(__file__).resolve().parent / "corpus"
PRESENCE = 'files = ["README.md", "README.rst", "README"]\n'


@pytest.fixture(scope="module")
def report() -> CorpusReport:
    return run_corpus(load_framework(FRAMEWORK), CORPUS_ROOT)


def test_no_false_pass(report: CorpusReport) -> None:
    unexpected, _stale = gate(report, [])
    assert not unexpected, "false PASS on the corpus:\n" + "\n".join(v.describe() for v in unexpected)
    assert not [c for c in report.controls if c.verdict == "false_pass"]


def test_labels_name_framework_controls(report: CorpusReport) -> None:
    assert not report.unknown_labels, f"labels for controls the framework does not define: {report.unknown_labels}"


def test_every_fixture_is_measured(report: CorpusReport) -> None:
    measured = {c.fixture for c in report.controls}
    missing = sorted(p.name for p in fixture_dirs(CORPUS_ROOT) if p.name not in measured)
    assert not missing, f"fixtures with no measured control: {missing}"


def test_every_step_is_tested(report: CorpusReport) -> None:
    """A gate that measures nothing passes; every step here produced something other than ERROR."""
    cov = coverage(report)
    assert (cov.steps, cov.untested_steps) == (2, [])


def test_gate_catches_a_presence_check_that_concludes_pass(tmp_path: Path) -> None:
    """With ``existence = true`` a README's presence would conclude PASS; the TODO README shows that is wrong."""
    impl = get_implementation(FRAMEWORK)
    assert impl is not None
    toml = Path(str(impl.get_framework_config_path())).read_text(encoding="utf-8")
    assert toml.count(PRESENCE) == 1
    promoted = tmp_path / "hello.toml"
    promoted.write_text(toml.replace(PRESENCE, PRESENCE + "existence = true\n"), encoding="utf-8")

    unexpected, _stale = gate(run_corpus(framework_from_toml(promoted), CORPUS_ROOT), [])

    assert [(v.fixture, v.control_id, v.step_index) for v in unexpected] == [("readme-placeholder", "HELLO-01.01", 0)]
