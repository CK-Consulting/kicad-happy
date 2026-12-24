#!/usr/bin/env python3
"""PM-001 judges a turned part by its courtyard, not the box round it.

A module turned 59 degrees to sit square to a slanted board edge has a
bounding box half as large again as itself. The overlap check compared boxes,
so a capacitor beside the module, clear of it, was reported as overlapping it.
A part at an angle that is not a multiple of 90 degrees now keeps its
courtyard's outline, and the overlap is the area the two shapes share.

Run directly (``python3 skills/test_courtyard_turned.py``) or under pytest.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent / "kicad" / "scripts"
sys.path.insert(0, str(SCRIPTS))

from analyze_pcb import (_convex_overlap_area, analyze_pcb,  # noqa: E402
                         analyze_placement)

BOARD = """(kicad_pcb (version 20240108) (generator "test")
  (general (thickness 1.6))
  (layers (0 "F.Cu" signal) (31 "B.Cu" signal) (44 "Edge.Cuts" user))
  (gr_rect (start 0 0) (end 60 60) (layer "Edge.Cuts") (stroke (width 0.1) (type default)))
  (footprint "T:Module" (layer "F.Cu") (at 30 30 %(angle)s)
    (property "Reference" "U1" (at 0 0) (layer "F.SilkS"))
    (fp_rect (start -4 -6) (end 4 6) (layer "F.CrtYd") (stroke (width 0.05) (type default)))
  )
  (footprint "T:Cap" (layer "F.Cu") (at %(cx)s %(cy)s)
    (property "Reference" "C1" (at 0 0) (layer "F.SilkS"))
    (fp_rect (start -1 -0.5) (end 1 0.5) (layer "F.CrtYd") (stroke (width 0.05) (type default)))
  )
)
"""


def _overlaps(angle, cx, cy):
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "b.kicad_pcb"
        f.write_text(BOARD % {"angle": angle, "cx": cx, "cy": cy})
        result = analyze_pcb(str(f))
    fps = {fp["reference"]: fp for fp in result["footprints"]}
    assert set(fps) == {"U1", "C1"} and all("courtyard" in fp for fp in fps.values())
    found = analyze_placement(result["footprints"], {}).get("courtyard_overlaps", [])
    return fps, found


def test_a_turned_rectangle_is_bounded_by_all_four_corners():
    fps, _ = _overlaps(45, 50, 50)
    cy = fps["U1"]["courtyard"]
    # Half-diagonal reach of an 8 x 12 rectangle at 45 degrees: (4 + 6) / sqrt(2).
    for key, want in (("min_x", 22.929), ("max_x", 37.071), ("min_y", 22.929), ("max_y", 37.071)):
        assert abs(cy[key] - want) < 0.01, (key, cy[key])
    assert len(cy["outline"]) == 4


def test_a_part_inside_the_box_but_clear_of_the_turned_part_is_not_an_overlap():
    # (36, 24) is inside U1's box (22.9..37.1) and 3.5 mm clear of U1 itself.
    fps, found = _overlaps(45, 36, 24)
    assert fps["C1"]["courtyard"]["max_x"] > fps["U1"]["courtyard"]["min_x"]
    assert found == []


def test_a_part_on_the_turned_part_is_an_overlap_of_its_true_area():
    _, found = _overlaps(45, 30, 30)
    assert len(found) == 1
    assert abs(found[0]["overlap_mm2"] - 2.0) < 0.01     # the whole 2 x 1 capacitor


def test_parts_at_right_angles_are_judged_as_before():
    fps, found = _overlaps(90, 35, 30)
    assert "outline" not in fps["U1"]["courtyard"]
    assert len(found) == 1 and abs(found[0]["overlap_mm2"] - 2.0) < 0.01
    _, found = _overlaps(90, 38, 30)                    # box 24..36: clear
    assert found == []


def test_a_curved_courtyard_keeps_its_box():
    """Only an arc's ends and midpoint are read: a hull of those would cut
    through a round courtyard and miss a part inside it (Codex, PR #6)."""
    board = BOARD.replace(
        '(fp_rect (start -4 -6) (end 4 6) (layer "F.CrtYd")',
        '(fp_arc (start -5 0) (mid 0 -5) (end 5 0) (layer "F.CrtYd") (stroke (width 0.05) (type default)))\n'
        '    (fp_arc (start 5 0) (mid 0 5) (end -5 0) (layer "F.CrtYd")')
    assert board != BOARD
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "b.kicad_pcb"
        f.write_text(board % {"angle": 30, "cx": 34.098, "cy": 31.098})
        result = analyze_pcb(str(f))
    fps = {fp["reference"]: fp for fp in result["footprints"]}
    assert "outline" not in fps["U1"]["courtyard"]
    found = analyze_placement(result["footprints"], {}).get("courtyard_overlaps", [])
    assert len(found) == 1


def test_shared_area_of_two_convex_shapes():
    square = [(0, 0), (2, 0), (2, 2), (0, 2)]
    assert abs(_convex_overlap_area(square, [(1, 1), (3, 1), (3, 3), (1, 3)]) - 1.0) < 1e-9
    assert _convex_overlap_area(square, [(2, 0), (4, 0), (4, 2), (2, 2)]) < 1e-9     # touching
    assert _convex_overlap_area(square, [(5, 5), (6, 5), (6, 6)]) == 0.0
    # Either winding.
    assert abs(_convex_overlap_area(square, [(1, 3), (3, 3), (3, 1), (1, 1)]) - 1.0) < 1e-9


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
