"""Saved Routes (item 8, 1.4.10, approved by Kooki3z): the route saved under a name and loaded again from a list in
game (SavedRoutes.lua): save, list, load, rename, delete, kept in the saved variables (a /reload), broken saved data
passed over, the map menu's button (both maps), the slash commands and the controller."""
import pytest

pytest.importorskip("lupa.lua51")


def _game():
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    lua.execute("AGPS_PRINTS = {} AGPS_NS.Print = function(m) AGPS_PRINTS[#AGPS_PRINTS + 1] = m end")
    return lua, ns


def _route(lua, ns, n=3):
    stops = ",".join(f"{{ x = {-9000 + i * 150}.0, y = {400 + i * 90}.0, cont = 0, name = 'Stop {i}' }}"
                     for i in range(1, n + 1))
    ns.Nav.SetStops(lua.eval("{" + stops + "}"))


def _stops(ns):
    return [(round(d.x), round(d.y), d.cont, str(d.name)) for d in ns.Nav.stops.values()]


def _names(ns):
    return [str(it.e.name) for it in ns.SavedRoutes.List().values()]


def test_save_list_load_rename_delete():
    lua, ns = _game()
    R, N = ns.SavedRoutes, ns.Nav
    assert R.Save("Nothing")[1] == "empty"  # (no route: nothing saved)
    _route(lua, ns)
    want = _stops(ns)
    assert R.DefaultName() == "Stop 3"
    assert R.Save("") == "Stop 3"  # (no name: the last stop's)
    assert R.Save("My herbs") == "My herbs"
    assert _names(ns) == ["My herbs", "Stop 3"]
    assert R.Save("my HERBS")[1] == "exists"  # (a name once, case ignored)
    assert R.DefaultName() == "Stop 3 (2)"
    # another route, then the saved one back: the same stops, the old ones gone
    N.Clear()
    N.SetDestination(-8000.0, 100.0, 0, "Elsewhere")
    i = R.Find("my herbs")
    assert R.Load(i) == 3
    assert _stops(ns) == want
    # rename: a taken name refused, an empty one too
    assert R.Rename(i, "Stop 3")[1] == "exists"
    assert R.Rename(i, "   ")[1] == "empty"
    assert R.Rename(i, "Herb loop") == "Herb loop"
    assert _names(ns) == ["Herb loop", "Stop 3"]
    # delete
    assert R.Delete(R.Find("Stop 3"))
    assert _names(ns) == ["Herb loop"]
    # the saved stops are plain places: a guide's key or a corpse run isn't saved
    saved = ns.db.savedRoutes[1].stops[1]
    assert set(k for k in saved.keys()) <= {"x", "y", "cont", "z", "name", "npcId", "npcName"}


def test_kept_over_a_reload_and_bad_saved_data_is_passed_over():
    lua, ns = _game()
    R = ns.SavedRoutes
    _route(lua, ns, 2)
    R.Save("Keep me")
    saved = ns.db.savedRoutes
    # the saved table as the game writes it and reads it back (AzerothGPSDB): a hand-edited or broken one beside it
    lua.execute("""
      local t = AGPS_NS.db.savedRoutes
      t[#t + 1] = "junk"
      t[#t + 1] = { name = "", stops = { { x = 1, y = 2, cont = 0 } } }
      t[#t + 1] = { name = "No stops", stops = {} }
      t[#t + 1] = { name = "Bad stops", stops = { { x = "1", y = 2, cont = 0 }, 7 } }
      t[#t + 1] = { name = "Half good", stops = { { x = 10, y = 20, cont = 1, name = 5 }, { y = 3 } } }
      t[#t + 1] = { name = "Loop", stops = "nope" }
    """)
    n = len(list(saved.values()))
    assert _names(ns) == ["Half good", "Keep me"]
    # nothing dropped by reading it: kept for good
    assert len(list(ns.db.savedRoutes.values())) == n
    hg = R.Find("Half good")
    assert R.Load(hg) == 1 and _stops(ns)[0][:3] == (10, 20, 1)
    # a /reload: the saved variables kept, the window made again
    lua.execute("AGPS_SAVED = AGPS_NS.db.savedRoutes")
    lua.execute("AGPS_NS.db.savedRoutes = nil")
    assert _names(ns) == []
    lua.execute("AGPS_NS.db.savedRoutes = AGPS_SAVED")
    assert _names(ns) == ["Half good", "Keep me"]


def test_a_route_in_its_listed_order_or_a_loop_comes_back_so():
    lua, ns = _game()
    R, N = ns.SavedRoutes, ns.Nav
    _route(lua, ns, 3)
    N.keepOrder = True
    R.Save("Listed")
    N.Clear()
    R.Load(R.Find("Listed"))
    assert N.keepOrder and [s[3] for s in _stops(ns)] == ["Stop 1", "Stop 2", "Stop 3"]
    # (round the player: a farming loop leaves out nodes by the other faction's guards (N.FarmNodesAllowed), and the
    # stops above sit at Stormwind's gates)
    x, y, cont = tuple(ns.Geo.PlayerWorld())[:3]
    nodes = lua.eval(f"{{ {{ x = {x + 40}, y = {y}, cont = {cont}, name = 'A' }}, {{ x = {x - 60}, y = {y + 50}, cont = {cont}, name = 'B' }},"
                     f" {{ x = {x - 10}, y = {y + 120}, cont = {cont}, name = 'C' }} }}")
    N.SetLoop(nodes)
    assert N.loop and N.loopAvoided == 0
    R.Save("Farm")
    N.Clear()
    assert not N.loop
    R.Load(R.Find("Farm"))
    assert N.loop and len(_stops(ns)) == 3


def test_the_window_saves_loads_and_asks_before_deleting():
    lua, ns = _game()
    R = ns.SavedRoutes
    _route(lua, ns, 2)
    f = R.Toggle(True)
    assert f.IsShown(f)
    assert str(f.placeholder.GetText(f.placeholder)) == "Stop 2"
    f.box.SetText(f.box, "Trip one")
    f.save.GetScript(f.save, "OnClick")(f.save)
    assert _names(ns) == ["Trip one"]
    assert f.rows[1].IsShown(f.rows[1]) and str(f.rows[1].text.GetText(f.rows[1].text)) == "Trip one"
    assert str(f.rows[1].count.GetText(f.rows[1].count)) == "2 stops"
    # the same name again: asked to replace
    f.box.SetText(f.box, "trip one")
    f.save.GetScript(f.save, "OnClick")(f.save)
    q = ns.lastAsk
    assert q.IsShown(q) and "Trip one" in str(q.text.GetText(q.text))
    q.no.GetScript(q.no, "OnClick")(q.no)
    # rename in the box
    f.rename.GetScript(f.rename, "OnClick")(f.rename)
    assert f.renaming and str(f.box.GetText(f.box)) == "Trip one"
    f.box.SetText(f.box, "Trip two")
    f.box.GetScript(f.box, "OnEnterPressed")(f.box)
    assert _names(ns) == ["Trip two"]
    # delete asks first; No keeps it, Delete takes it out
    f.delete.GetScript(f.delete, "OnClick")(f.delete)
    q = ns.lastAsk
    assert q.IsShown(q)
    q.no.GetScript(q.no, "OnClick")(q.no)
    assert _names(ns) == ["Trip two"]
    f.delete.GetScript(f.delete, "OnClick")(f.delete)
    q = ns.lastAsk
    q.yes.GetScript(q.yes, "OnClick")(q.yes)
    assert _names(ns) == []
    assert f.empty.IsShown(f.empty)


def test_the_map_menu_entry_and_the_slash_commands():
    lua, ns = _game()
    G = ns.GPS
    # (in Map Layers > Route since item 257, Kooki3z 2026-12-09: not a slot of the menu's own any more)
    ids = [str(t.id) for t in G.QuickSlots().values()]
    assert "savedRoutes" not in ids
    t = G.QuickById("savedRoutes")
    assert t.nested
    route = G.QuickById("layers_route")
    assert "savedRoutes" in [str(i) for i in route.subMembers.values()]
    assert G.FlyoutFor("savedRoutes") == "import"
    _route(lua, ns, 2)
    lua.execute("SlashCmdList.AZEROTHGPS('saveroute Evening run')")
    assert _names(ns) == ["Evening run"]
    ns.Nav.Clear()
    lua.execute("SlashCmdList.AZEROTHGPS('loadroute evening RUN')")
    assert len(_stops(ns)) == 2
    lua.execute("SlashCmdList.AZEROTHGPS('routes')")
    assert ns.SavedRoutes.Window().IsShown(ns.SavedRoutes.Window())


def test_the_controller_picks_loads_saves_and_deletes():
    lua, ns = _game()
    R, N = ns.SavedRoutes, ns.Nav
    _route(lua, ns, 2)
    R.Save("A route")
    _route(lua, ns, 3)
    R.Save("B route")
    f = R.Toggle(True)
    run = lambda *ids: R.PadRun(lua.table_from({i: True for i in ids}))  # noqa: E731
    assert R.Selected()[0] == R.Find("A route")
    run("panDown")
    assert R.Selected()[0] == R.Find("B route")
    run("panDown")  # (round at the end)
    assert R.Selected()[0] == R.Find("A route")
    run("select")
    assert len(_stops(ns)) == 2 and not f.IsShown(f)  # (loaded: the window closes)
    f = R.Toggle(True)
    run("menu")  # (Y: saved under its suggested name)
    assert "Stop 2" in _names(ns)
    run("remove")  # (X: asked first)
    assert ns.Pad.Question()
    assert run("panDown") is None  # (the question's own: not the window's)
    ns.lastAsk.yes.GetScript(ns.lastAsk.yes, "OnClick")(ns.lastAsk.yes)
    assert len(_names(ns)) == 2
    run("back")
    assert not f.IsShown(f)
    assert run("select") is None  # (closed: nothing of its own)


def test_the_window_opens_centered_on_the_map_it_was_opened_from():
    # (Kooki3z 2026-12-08, testing 1.4.10: it opened in the screen's middle; centered on the map instead, each time it
    # opens: the AzerothGPS map window, the world map in world-map mode, the screen with no map up. ns.CenterOnMap)
    lua, ns = _game()
    G, R, st = ns.GPS, ns.SavedRoutes, ns.settings.gps

    same = lua.eval("rawequal")

    def on(w, host):
        pt = w._pts["CENTER"]
        return same(pt[2], host) and pt[3] == "CENTER"

    st.shown, st.minimized, st.replaceMinimap, st.useWorldMap = True, None, False, False
    G.ApplySettings()
    G.Frame().Show(G.Frame())
    w = R.Toggle(True)
    assert on(w, G.Frame())
    # (moved away, closed and opened again: back on the map)
    w.ClearAllPoints(w)
    w.SetPoint(w, "TOPLEFT", lua.globals().UIParent, "TOPLEFT", 5, -5)
    R.Toggle(False)
    R.Toggle(True)
    assert on(w, G.Frame())
    # world-map mode: the world map's center
    from test_world_map_host import SETUP
    lua.execute(SETUP)
    R.Toggle(False)
    st.useWorldMap = True
    G.ApplySettings()
    lua.globals().ToggleWorldMap()
    assert G.WorldMapHosted()
    R.Toggle(True)
    assert on(w, lua.globals().WorldMapFrame)
    lua.execute("WorldMapFrame:Hide()")
    # no map up (/agps routes): the screen's center
    R.Toggle(False)
    st.useWorldMap = False
    G.ApplySettings()
    G.Frame().Hide(G.Frame())
    R.Toggle(True)
    assert on(w, lua.globals().UIParent)


def test_the_herb_list_opens_centered_on_the_map_too():
    # (Kooki3z's rule for every map-launched popup, 2026-12-08: Find Herbs and Ore centered on the map it was opened
    # from each time it opens, not only the first time; ns.CenterOnMap)
    lua, ns = _game()
    G, Lay, st = ns.GPS, ns.Layers, ns.settings.gps
    same = lua.eval("rawequal")
    st.shown, st.minimized, st.replaceMinimap, st.useWorldMap = True, None, False, False
    G.ApplySettings()
    G.Frame().Show(G.Frame())
    f = Lay.ShowNodeFinder()
    assert same(f._pts["CENTER"][2], G.Frame())
    f.ClearAllPoints(f)
    f.SetPoint(f, "TOPLEFT", lua.globals().UIParent, "TOPLEFT", 5, -5)
    f.Hide(f)
    G.Frame().Hide(G.Frame())
    f = Lay.ShowNodeFinder()  # (no map up: the screen's middle)
    assert same(f._pts["CENTER"][2], lua.globals().UIParent)
    G.Frame().Show(G.Frame())
    f.Hide(f)
    f = Lay.ShowNodeFinder()
    assert same(f._pts["CENTER"][2], G.Frame())


def test_a_guide_stop_offers_its_place_not_its_step_text():
    # (item 266, Kooki3z 2026-12-09: the name box offered a guide step's text, "Enter the SFK Instance portal. Zone in")
    lua, ns = _game()
    R, N = ns.SavedRoutes, ns.Nav
    step = "Enter the SFK Instance portal. Zone in"
    N.SetStops(lua.eval("{ { x = -9000.0, y = 400.0, cont = 0, name = 'Goldshire' },"
                        f" {{ x = -231.7, y = 1568.4, cont = 0, name = '{step}', rxp = 'sfk:12' }} }}"))
    assert ns.Nav.IsGuideStop(N.stops[2])
    f = R.Toggle(True)
    offered = str(f.placeholder.GetText(f.placeholder))
    assert offered == "Silverpine Forest", offered  # (its zone's)
    assert R.Save("") == "Silverpine Forest"
    # at a guide step's NPC: the NPC's name
    N.stops[2].npcName = "Deathstalker Adamant"
    assert R.SuggestedName() == "Deathstalker Adamant"
    # a guide stop nowhere named: nothing offered; saved with no name typed, "Route"
    N.SetStops(lua.eval(f"{{ {{ x = 50000.0, y = 50000.0, cont = 0, name = '{step}', guideAhead = 'rxp' }} }}"))
    assert R.SuggestedName() == ""
    R.Toggle(False)
    f = R.Toggle(True)
    assert str(f.placeholder.GetText(f.placeholder)) == ""
    assert R.Save("") == "Route"
    # (a stop the player put in keeps its own name, as before)
    _route(lua, ns, 2)
    assert R.SuggestedName() == "Stop 2"
