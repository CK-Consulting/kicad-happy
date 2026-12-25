#!/usr/bin/env python3
"""A board in the "challenging" DFM tier is a question for the fab, not a failure.

The tier means some figure is below the advanced price band of the house the
limits were taken from. The check's message has always said to verify the
fab's capability, and it failed the gate all the same, so a board its fab can
build was refused a release over a 0.075mm annular ring. It warns: the gate's
verdict is WARN, and strict mode still makes it a failure.

Run directly (``python3 skills/test_fab_release_gate_dfm.py``) or under pytest.
"""

from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent / "kicad" / "scripts"
sys.path.insert(0, str(SCRIPTS))

from fab_release_gate import check_dfm, run_gate  # noqa: E402


def _pcb(tier: str) -> dict:
    return {
        "dfm_summary": {"dfm_tier": tier, "metrics": {"min_annular_ring_mm": 0.075}},
        "findings": [{"category": "dfm", "parameter": "annular_ring",
                      "actual_mm": 0.075, "advanced_limit_mm": 0.1}],
    }


def _dfm(tier: str) -> dict:
    (check,) = check_dfm(_pcb(tier))
    return check


def test_a_challenging_board_warns_and_says_what_to_ask_the_fab():
    check = _dfm("challenging")
    assert check["status"] == "warn"
    assert "verify fab house capability" in check["message"]
    assert check["details"]["violations"] == [
        {"parameter": "annular_ring", "actual_mm": 0.075, "limit_mm": 0.1}]


def test_an_extreme_board_still_fails():
    assert _dfm("extreme")["status"] == "fail"


def test_the_gate_as_a_whole_warns_and_strict_mode_fails_it():
    assert run_gate({}, _pcb("challenging"))["overall_status"] == "WARN"
    assert run_gate({}, _pcb("challenging"), strict=True)["overall_status"] == "FAIL"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
