"""A failed check holds the NPC's nearby spots too, not only its own key (2026-12-13: the review shipped Kobold Vermin,
npc 6, and a second Archmage Tervosh stop, npc 4967, again). mark_failed_checks marks one key, npc:<id>:<map>:<x>:<y>
with the averaged spot rounded; the next day's sightings averaged a few dozen yards off, past volunteers.CLUSTER_YD, so
the find came in under a new key with no mark and shipped, and the shipped-data tests went red again (the kobold 92 yd
from its mark, Tervosh 385 yd from his). Now an unapproved NPC find within FAILED_NEAR_YD of a marked find of the same
id is listed with that why; and the hostile mobs test_shipped_npcs forbids never ship at all."""

from __future__ import annotations

import json

from azerothgps import npcspots
from azerothgps import volunteer_review as VR
from test_volunteers_review_daily import ME, _by, info, npc, world  # noqa: F401 (the fixture)

WHY = "test_world_coverage: a second Shipped Vendor stop at the tower foot"


def _seed(w, finds: dict):
    p = w["cache"].parent / VR.STATE_FILE
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"finds": finds, "flips": {}}), encoding="utf-8")


def _marked(nid, x, y, why=WHY, **kw):
    return {f"npc:{nid}:0:{round(x)}:{round(y)}": {
        "ident": ["npc", nid], "cont": 0, "x": x, "y": y, "name": "Shipped Vendor", "kind": "npc", "status": "listed",
        "why": [why], "failed_check": why, "first": "2026-12-03", "last": "2026-12-03", **kw}}


def _state(w):
    return json.loads((w["cache"].parent / VR.STATE_FILE).read_text(encoding="utf-8"))["finds"]


def test_a_spot_drifted_past_its_marked_key_is_still_listed_not_shipped(world):  # noqa: F811
    # (the fixture's npc 100 sighting at -8900, 1200 ships; a mark 112 yd off, as the kobold's drift was, holds it)
    _seed(world, _marked(100, -8800.0, 1150.0))
    d = _by(world["go"]())[100]
    assert d["cat"] == "listed" and WHY in d["why"][0], d
    assert d["key"] != "npc:100:0:-8800:1150"  # (its own key: the drift the old check missed)
    npcs = (world["addon"] / "Data" / "Npcs.lua").read_text(encoding="utf-8")
    assert "-8900" not in npcs
    # (not copied onto the new key: a mark never spreads from spot to spot across the map day by day)
    assert not _state(world)[d["key"]].get("failed_check")


def test_a_mark_far_off_or_on_another_npc_holds_nothing(world):  # noqa: F811
    _seed(world, {**_marked(100, -8900.0, 1200.0 + VR.FAILED_NEAR_YD + 60),
                  **_marked(300500, -8900.0, 1210.0)})
    d = _by(world["go"]())[100]
    assert d["cat"] == "ship_npc", d


def test_an_approved_nearby_find_ships(world):  # noqa: F811
    _seed(world, _marked(100, -8800.0, 1150.0))
    key = _by(world["go"]())[100]["key"]
    assert _by(world["go"](approve=[key]))[100]["cat"] == "ship_npc"


def test_kobold_vermin_and_hogger_never_ship_even_approved(world):  # noqa: F811
    day = world["cache"] / "2026" / "12" / "01"
    (day / "s9.json").write_text(json.dumps({"meta": {"install": ME}, "data": "AGPSC2\n" + ";".join([
        npc(6, -8839, -86, name="Kobold Vermin"), info(6, "Kobold Vermin", "", "a", "v"),
        npc(448, -9200, -150, name="Hogger"), info(448, "Hogger", "", "a", "v"),
        npc(300777, -8700, 1300, name="Kobold Vermin"), info(300777, "Kobold Vermin", "", "a", "v"),
    ]), "reports": []}), encoding="utf-8")
    res = world["go"]()
    by = _by(res)
    for nid in (6, 448, 300777):
        assert by[nid]["cat"] == "listed" and "test_shipped_npcs" in by[nid]["why"][0], by[nid]
    res = world["go"](approve=[by[6]["key"], by[448]["key"], by[300777]["key"]])
    assert all(_by(res)[nid]["cat"] == "listed" for nid in (6, 448, 300777))
    _, npcs = npcspots.parse_lua((world["addon"] / "Data" / "Npcs.lua").read_text(encoding="utf-8"))
    assert not {6, 448, 300777} & set(npcs)
    assert not any(n["name"] in ("Kobold Vermin", "Hogger") for n in npcs.values())
