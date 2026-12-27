#!/usr/bin/env python3
"""A via in a pad joins the pad, and PS-002 needs a plane to call split.

The connectivity graph joined a pad or a via to a track that ends on it and
to a zone fill, and nothing else. A pad whose only way out is a via inside
it, with the track on another layer, was therefore an island of its own: on a
routed 6-layer board with in-pad vias under a BGA, 21 nets were counted in
two to four pieces where KiCad's DRC found nothing unconnected. PS-002 then
reported one of them, a 3.3 V supply routed as tracks, as "plane split: 4
islands" on a board whose only zones were ground.

Two faults, one each side of that sentence. A via whose copper lies on a
pad's copper, on a layer both are on, is now joined to it. And PS-002 looks
only at nets that have a zone: a net routed as tracks has no plane.

Run directly (``python3 skills/test_via_in_pad_connectivity.py``) or under
pytest.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent / "kicad" / "scripts"
sys.path.insert(0, str(SCRIPTS))

from cross_analysis import check_plane_splits  # noqa: E402
from pcb_connectivity import build_connectivity_graph  # noqa: E402


def _pad(ref, x, y, *, w=0.6, h=0.6, shape="rect", angle=0.0, layers=("F.Cu",), net="VCC"):
    pad = {"number": "1", "shape": shape, "abs_x": x, "abs_y": y, "width": w, "height": h,
           "layers": list(layers), "net_name": net}
    if angle:
        pad["angle"] = angle
    return {"reference": ref, "pads": [pad]}


def _via(x, y, *, size=0.4, layers=("F.Cu", "B.Cu"), net="VCC"):
    return {"x": x, "y": y, "size": size, "drill": size / 2, "net": net, "layers": list(layers)}


def _seg(x1, y1, x2, y2, *, layer="B.Cu", width=0.2, net="VCC"):
    return {"x1": x1, "y1": y1, "x2": x2, "y2": y2, "layer": layer, "width": width, "net": net}


def _islands(footprints, vias, segments, net="VCC"):
    graph = build_connectivity_graph(footprints, {"segments": segments}, {"vias": vias}, None, [], {})
    return graph[net]["islands"], graph[net]


def test_two_pads_joined_only_by_vias_in_them_are_one_island():
    """Front-side pads, a via at each one's centre, the track on the back."""
    pads = [_pad("R1", 10, 10), _pad("R2", 20, 10)]
    vias = [_via(10, 10), _via(20, 10)]
    islands, graph = _islands(pads, vias, [_seg(10, 10, 20, 10)])
    assert islands == 1, graph
    assert graph["disconnected_pads"] == [] and graph["gaps"] == []


def test_a_via_off_centre_in_a_long_pad_is_still_in_it():
    """0.6 mm from the centre of a 1.75 x 0.6 pad: outside the circle that
    fits the pad's short side, on its copper all the same."""
    pads = [_pad("U1", 10, 10, w=1.75, h=0.6, shape="roundrect"), _pad("R2", 20, 10)]
    vias = [_via(10.6, 10, size=0.4), _via(20, 10)]
    islands, graph = _islands(pads, vias, [_seg(10.6, 10, 20, 10)])
    assert islands == 1, graph


def test_the_pads_angle_decides_which_way_its_long_side_runs():
    """KiCad turns a pad at angle a so that its width runs along
    (cos a, -sin a) in board coordinates, y down. A via 0.6 mm from the centre
    of a 1.75 x 0.6 pad is on the pad along that line and clear of it at the
    mirror-image point."""
    a = math.radians(30)
    for sign, want in ((-1, 1), (+1, 2)):
        vx, vy = 10 + 0.6 * math.cos(a), 10 + sign * 0.6 * math.sin(a)
        pads = [_pad("U1", 10, 10, w=1.75, h=0.6, angle=30.0), _pad("R2", 20, 10)]
        vias = [_via(vx, vy, size=0.2), _via(20, 10)]
        islands, graph = _islands(pads, vias, [_seg(vx, vy, 20, 10)])
        # Off the pad: the pad alone, and the via with its track and the far pad.
        assert islands == want, (sign, graph)


def test_a_via_beside_a_pad_is_not_in_it():
    """0.05 mm of bare board between the via's copper and the pad's: a real
    gap, and it stays one. Proximity is not contact."""
    pads = [_pad("R1", 10, 10, w=0.6, h=0.6), _pad("R2", 20, 10)]
    #         pad edge at x = 10.3; via copper from 10.35 to 10.75
    vias = [_via(10.55, 10, size=0.4), _via(20, 10)]
    islands, graph = _islands(pads, vias, [_seg(10.55, 10, 20, 10)])
    assert islands == 2, graph
    assert graph["disconnected_pads"], graph


def test_a_via_that_overlaps_the_pads_edge_touches_it():
    """Copper on copper is a join in KiCad wherever the via's centre is."""
    pads = [_pad("R1", 10, 10, w=0.6, h=0.6), _pad("R2", 20, 10)]
    #         pad edge at x = 10.3; via copper from 10.25 to 10.65
    vias = [_via(10.45, 10, size=0.4), _via(20, 10)]
    islands, graph = _islands(pads, vias, [_seg(10.45, 10, 20, 10)])
    assert islands == 1, graph


def test_a_rounded_pads_corner_is_not_assumed_to_be_copper():
    """A roundrect's corner radius is not carried with the pad, so its corner
    is taken as cut off as far as it can be. A via in the very corner of the
    rectangle is on a rect pad and is not known to be on a roundrect."""
    for shape, want in (("rect", 1), ("roundrect", 2)):
        pads = [_pad("R1", 10, 10, w=2.0, h=2.0, shape=shape), _pad("R2", 20, 10)]
        vias = [_via(10.95, 10.95, size=0.1), _via(20, 10)]
        islands, graph = _islands(pads, vias, [_seg(10.95, 10.95, 20, 10)])
        assert islands == want, (shape, graph)


def test_a_roundrects_corner_may_be_cut_as_well_as_rounded():
    """KiCad writes a chamfered pad as a roundrect too, and a chamfer takes
    more of the corner than the roundest rounding does. A via near the end
    of a 1.75 x 0.6 pad, 0.18 mm off its middle, is inside the oval of that
    size and outside the same pad chamfered as far as it goes; its copper
    stops 0.01 mm short. The same via on the pad's middle line is on both."""
    for across, want in ((0.18, 2), (0.0, 1)):
        pads = [_pad("U1", 10, 10, w=1.75, h=0.6, shape="roundrect"), _pad("R2", 20, 10)]
        vias = [_via(10.78, 10 + across, size=0.1), _via(20, 10)]
        islands, graph = _islands(pads, vias, [_seg(10.78, 10 + across, 20, 10)])
        assert islands == want, (across, graph)


def test_a_trapezoid_is_known_only_at_its_centre():
    """A trapezoid's taper is not carried with the pad, and a circle on its
    short side can reach past its narrow end (Codex, PR #8). Only its centre
    is known to be copper: a via over the centre is in the pad, and one
    0.3 mm off it, inside the pad's nominal 1 x 1, is not known to be."""
    for off, want in ((0.0, 1), (0.3, 2)):
        pads = [_pad("U1", 10, 10, w=1.0, h=1.0, shape="trapezoid"), _pad("R2", 20, 10)]
        vias = [_via(10 + off, 10, size=0.4), _via(20, 10)]
        islands, graph = _islands(pads, vias, [_seg(10 + off, 10, 20, 10)])
        assert islands == want, (off, graph)
    # A custom pad's size is its anchor's, a rectangle or a circle, and the
    # circle on its short side is inside either.
    pads = [_pad("U1", 10, 10, w=1.0, h=1.0, shape="custom"), _pad("R2", 20, 10)]
    vias = [_via(10.3, 10, size=0.4), _via(20, 10)]
    islands, graph = _islands(pads, vias, [_seg(10.3, 10, 20, 10)])
    assert islands == 1, graph


def test_a_via_that_does_not_reach_the_pads_layer_is_not_in_it():
    """A buried via under a front-side pad shares no layer with it."""
    pads = [_pad("R1", 10, 10), _pad("R2", 20, 10, layers=("B.Cu",))]
    vias = [_via(10, 10, layers=("In1.Cu", "B.Cu"))]
    segs = [_seg(10, 10, 20, 10, layer="B.Cu"), _seg(0, 0, 1, 0, layer="F.Cu"), _seg(0, 0, 1, 0, layer="In1.Cu")]
    islands, graph = _islands(pads, vias, segs)
    assert graph["components"]["R1:1"] != graph["components"]["R2:1"], graph


def test_a_via_on_another_nets_pad_is_not_joined_to_it():
    pads = [_pad("R1", 10, 10, net="OTHER"), _pad("R2", 20, 10), _pad("R3", 30, 10, net="OTHER")]
    vias = [_via(10, 10), _via(20, 10)]
    graph = build_connectivity_graph(pads, {"segments": [_seg(10, 10, 20, 10)]}, {"vias": vias}, None, [], {})
    assert graph["VCC"]["islands"] == 1
    assert graph["OTHER"]["islands"] == 2      # its two pads have nothing between them


# --- PS-002 ----------------------------------------------------------------

def _split_board(zones):
    """A supply in two pieces of two pads each, a signal crossing between."""
    return {
        "connectivity_graph": {"VCC": {
            "islands": 2,
            "components": {"R1:1": 0, "R2:1": 0, "R3:1": 1, "R4:1": 1},
            "gaps": [{"layer": "F.Cu", "bbox": [10.0, 0.0, 20.0, 10.0], "between_islands": [0, 1]}],
            "disconnected_pads": [["R1:1", "R3:1"]]}},
        "tracks": {"segments": [_seg(15, 2, 15, 8, layer="F.Cu", net="SIG")]},
        "return_path_continuity": [{"net": "SIG", "reference_plane_coverage_pct": 40.0}],
        **({} if zones is None else {"zones": zones}),
    }


def test_a_split_is_reported_of_a_net_that_has_a_zone():
    zones = [{"net_name": "VCC", "layers": ["In1.Cu"]}]
    found = check_plane_splits({}, _split_board(zones))
    assert [(f["rule_id"], f["nets"][0]) for f in found] == [("PS-002", "VCC")], found


def test_a_net_with_no_zone_has_no_plane_to_split():
    """The board's only zones are another net's, a keepout, or none at all."""
    for zones in ([{"net_name": "GND", "layers": ["In1.Cu"]}],
                  [{"net_name": "VCC", "layers": ["F.Cu"], "is_keepout": True}],
                  []):
        assert check_plane_splits({}, _split_board(zones)) == [], zones


def test_a_board_whose_zones_were_not_recorded_is_judged_as_before():
    """An analysis with no zone list at all says nothing about planes."""
    found = check_plane_splits({}, _split_board(None))
    assert [f["nets"][0] for f in found] == ["VCC"], found


if __name__ == "__main__":
    tests = [(name, fn) for name, fn in sorted(globals().items())
             if name.startswith("test_") and callable(fn)]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"ok    {name}")
        except AssertionError as exc:
            failed += 1
            print(f"FAIL  {name}: {exc}")
    print(f"{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)
