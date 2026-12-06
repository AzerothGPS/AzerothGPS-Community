"""Shipped.why_new_npc's "new height" (2026-12-05, found by the website's known-sighting work): with no shipped spot
near, all() of none was True, so every Undercity sighting (shipped at level 10001, sighted as instance 0) was listed
as "a height for a shipped spot". The height is now judged only against spots near it, Undercity's level as 0."""

from azerothgps import npc_roam
from azerothgps import volunteer_dashboard as VD


def _shipped(spots):
    sh = VD.Shipped.__new__(VD.Shipped)
    sh.ids, sh.spots, sh.roam, sh.known, sh.spotted = {70}, {70: spots}, {}, [], set()
    return sh


def test_an_undercity_sighting_is_judged_against_its_undercity_spot():
    uc = npc_roam.UNDERCITY_LEVEL
    # (the spot's height is known: nothing new)
    assert _shipped([(uc, 1500.0, 240.0, 60.0, False)]).why_new_npc(70, 0, 1500.0, 245.0, 60.0, prec=5) == ""
    # (its height is wanted: a height for it)
    assert _shipped([(uc, 1500.0, 240.0, None, True)]).why_new_npc(70, 0, 1500.0, 245.0, 60.0, prec=5) == "new height"


def test_no_spot_near_says_nothing_about_a_height():
    sh = _shipped([(0, 1500.0, 240.0, None, True), (0, 1500.0, 300.0, 50.0, False)])
    # (near the second spot only, whose height is known)
    assert sh.why_new_npc(70, 0, 1500.0, 302.0, 50.0, prec=5) == ""
    assert sh.why_new_npc(70, 0, 1500.0, 241.0, 50.0, prec=5) == "new height"
