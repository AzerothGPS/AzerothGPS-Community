"""WoW Forever's own Gnomish Transporter trinket, 260819 (1.4.13, the SPF comparison, Kooki3z 2026-12-15).

From the client's own data (1.60.1.71427, read 2026-12-15): Item 260819 is a trinket (InventoryType 12) whose
ItemEffect casts 23453 "Gnomish Transporter" with 3 charges and the 4 h cooldown category 68003, the twin of the
Everlook Transporter trinket 260820 we already had. 23453's success lands on 23441's spell_target_position (Kalimdor
-7109.1, -3825.21: Gadgetzan; the server's world DB), the same landing as the Ultrasafe Transporter 18986.
Gate: in the bags, worn, and usable (IsUsableItem: its charges and whatever skill it asks), like 260820; it has
charges, so "Permanent items only" leaves it out."""

import pytest

from test_addon_lua import env, load, nav_env  # noqa: F401 (fixtures)
from test_travel_extras import DUROTAR, _teleports

pytest.importorskip("lupa")

GADGETZAN = (-7150.0, -3780.0)  # (Kalimdor: Gadgetzan's middle, a long way from Durotar)


def _trinket(lua, worn=True, usable=True):
    lua.execute(f"""
      AGPS_ITEMS = {{ [260819] = 1 }}
      AGPS_WORN, AGPS_USABLE = {'true' if worn else 'false'}, {'true' if usable else 'false'}
      IsEquippedItem = function(id) return id == 260819 and AGPS_WORN end
      IsUsableItem = function(id) return AGPS_USABLE end
    """)


def test_the_trinket_lands_in_gadgetzan(nav_env):  # noqa: F811
    lua, ns = nav_env
    T = _teleports(lua, ns)
    rows = {int(T.ITEMS[i][1]): T.ITEMS[i] for i in range(1, len(T.ITEMS) + 1)}
    it = rows[260819]
    assert (it[2], it[5]) == (1, "Gadgetzan")
    assert (it[3], it[4]) == pytest.approx((-7109.1, -3825.2), abs=0.2)
    assert (it[3], it[4]) == (rows[18986][3], rows[18986][4])  # (the Ultrasafe Transporter's landing)
    assert it.worn and it.charges and it[6] is None


def test_the_trinket_only_when_worn_and_usable(nav_env):  # noqa: F811
    lua, ns = nav_env
    T = _teleports(lua, ns)
    _trinket(lua, worn=False)
    T.Changed()
    assert len(T.Available(1, *DUROTAR)) == 0  # (in the bags, not worn)
    lua.execute("AGPS_WORN = true")
    T.Changed()
    rows = T.Available(1, *DUROTAR)
    assert len(rows) == 1 and rows[1].item == 260819 and rows[1][10] == "Gadgetzan"
    lua.execute("AGPS_USABLE = false")  # (charges used up, or the game says no)
    T.Changed()
    assert len(T.Available(1, *DUROTAR)) == 0
    lua.execute("AGPS_ITEMS = {}")  # (not had at all)
    T.Changed()
    assert len(T.Available(1, *DUROTAR)) == 0


def test_permanent_items_only_leaves_the_trinket_out(nav_env):  # noqa: F811
    lua, ns = nav_env
    T = _teleports(lua, ns)
    _trinket(lua)
    T.Changed()
    assert len(T.Available(1, *DUROTAR)) == 1
    ns.settings.gps.teleportsPermanentOnly = True
    T.Changed()
    assert len(T.Available(1, *DUROTAR)) == 0


def _first_ride(lua, ns, T):
    stop = lua.eval(f"{{ x = {GADGETZAN[0]}, y = {GADGETZAN[1]}, cont = 1 }}")
    legs, _ = ns.Nav.Plan(1, DUROTAR[0], DUROTAR[1], 7.0, stop, T.Available(1, *DUROTAR))
    return legs[1].ride


def test_the_route_to_gadgetzan_uses_the_worn_trinket_and_not_without_it(nav_env):  # noqa: F811
    lua, ns = nav_env
    load(lua, ns, "Turns.lua")
    T = _teleports(lua, ns)
    _trinket(lua)
    T.Changed()
    ride = _first_ride(lua, ns, T)
    assert ride and ride.item == 260819 and ride[10] == "Gadgetzan"
    # (the gate shut: not worn, so no teleport to start with)
    lua.execute("AGPS_WORN = false")
    T.Changed()
    ride = _first_ride(lua, ns, T)
    assert not (ride and ride.item == 260819)
