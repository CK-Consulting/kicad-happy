#!/usr/bin/env python3
"""KO-001 tests a keepout's outline, not the box round it.

A triangular keepout in a board's corner fills half its bounding box. The
check compared a part's centre and a via's position with the box, so a
capacitor and two vias beside the slanted side, all outside the triangle, were
reported as inside it and the board's review failed on a placement that broke
no rule. The outline is kept with the keepout and the point is tested against
it; a keepout that carries no outline is still judged by its box.

Run directly (``python3 skills/test_keepout_polygon.py``) or under pytest.
"""

from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent / "kicad" / "scripts"
sys.path.insert(0, str(SCRIPTS))

from analyze_pcb import _extract_keepout_zones, analyze_keepout_violations  # noqa: E402

# Right angle at the origin, slanted side from (4, 0) to (0, 4).
TRIANGLE = [[0.0, 0.0], [4.0, 0.0], [0.0, 4.0]]


def _zone(polygon=TRIANGLE) -> dict:
    zone = {
        "is_keepout": True,
        "name": "corner",
        "layers": ["*.Cu"],
        "keepout": {"footprints": True, "vias": True},
        "outline_bbox": [0.0, 0.0, 4.0, 4.0],
    }
    if polygon is not None:
        zone["outline_polygon"] = polygon
    return zone


def _violations(points, polygon=TRIANGLE) -> list[dict]:
    footprints = [{"reference": f"C{i}", "x": x, "y": y, "layer": "F.Cu"}
                  for i, (x, y) in enumerate(points)]
    vias = {"vias": [{"x": x, "y": y, "net": 1} for x, y in points]}
    keepouts = _extract_keepout_zones([_zone(polygon)], footprints)
    return analyze_keepout_violations(footprints, vias, keepouts)


def test_point_in_the_box_but_outside_the_triangle_is_clear():
    assert _violations([(3.0, 3.0)]) == []


def test_point_inside_the_triangle_is_reported_for_part_and_via():
    found = _violations([(1.0, 1.0)])
    assert [f.get("component") for f in found if "component" in f] == ["C0"]
    assert [(f["via_x"], f["via_y"]) for f in found if "via_x" in f] == [(1.0, 1.0)]


def test_point_on_any_edge_of_the_outline_is_inside():
    for point in [(2.0, 2.0), (0.0, 2.0), (2.0, 0.0), (4.0, 0.0)]:
        assert len(_violations([point])) == 2, point


def test_keepout_without_an_outline_falls_back_to_its_box():
    assert len(_violations([(3.0, 3.0)], polygon=None)) == 2


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
