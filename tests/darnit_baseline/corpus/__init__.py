"""The OpenSSF Baseline corpus: its fixtures, measured by ``darnit.testing.corpus`` (see README.md)."""

from pathlib import Path

CORPUS_ROOT = Path(__file__).resolve().parent
KNOWN_FALSE_PASS_FILE = CORPUS_ROOT / "known_false_pass.toml"
