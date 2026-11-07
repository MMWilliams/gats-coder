"""Source integrity for the provider-aware browser regression cohort."""
import hashlib
from pathlib import Path

from experiments import browser_directory_greetings_probe as probe


def test_provider_budget_source_is_covered_by_browser_probe_fingerprints():
    path = Path(probe.__file__).resolve().parents[1] / 'ledger' / 'browser_budget.py'
    hashes = probe.fingerprints()
    assert str(path) in hashes, 'Provider admission code must be sealed with the actor sources'
    assert hashes[str(path)] == hashlib.sha256(path.read_bytes()).hexdigest()
