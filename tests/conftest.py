"""Suite-wide test setup. Tests run with ``ARGUS_ENV_FILE=off``; use made-up variable names in them."""

from __future__ import annotations

import os

import pytest
from hypothesis import settings as _hyp

# Property tests (hypothesis): CI runs a fixed set of examples, so a red run is the same run on a re-try and a green
# one doesn't hide a flake behind luck; a local run explores new ones. HYPOTHESIS_PROFILE=deep hunts (thousands of
# examples per test) when admission, the lease book, the policy schedules or the procfs readers change.
_hyp.register_profile("ci", derandomize=True, deadline=None, print_blob=True, database=None)
_hyp.register_profile("dev", deadline=None)
_hyp.register_profile("deep", deadline=None, max_examples=3000)
_hyp.load_profile(os.environ.get("HYPOTHESIS_PROFILE") or ("ci" if os.environ.get("CI") else "dev"))


@pytest.fixture(autouse=True)
def _no_suite_file(monkeypatch: pytest.MonkeyPatch) -> None:
    """A developer's suite file (~/.config/argus/suite.env) is never read by a test."""
    monkeypatch.setenv("ARGUS_ENV_FILE", "off")
