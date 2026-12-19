"""1.4.16 (Kooki3z 2026-12-18, live, Wailing Caverns): talking to the Disciple of Naralex and starting his escort raised
a Lua error from AzerothGPS. Inside an instance the game gives other units' names as secret values (DungeonFix.lua), and
a secret value can't be a table key. Layers.lua's watch for a guard's directions (the hook on C_GossipInfo.SelectOption
/ SelectOptionByIndex, and DYNAMIC_GOSSIP_POI_UPDATED) looked up UnitName("npc") in its table of guides by name: an
error on any gossip choice made in a dungeon. A hidden name is now no name there; a guard's directions as before.

The checks marked so failed before the fix."""

import pytest

# (the game's hooksecurefunc, the mock's does nothing: the hook runs after the function, as the game's does; and
# C_GossipInfo's choices, there as Layers.lua loads)
PRE = """
  hooksecurefunc = function(t, name, fn)
    if type(t) == "string" then t, name, fn = _G, t, name end
    local orig = t[name]
    t[name] = function(...)
      local r = { orig(...) }
      fn(...)
      return unpack(r)
    end
  end
  C_GossipInfo.SelectOption = function() end
  C_GossipInfo.SelectOptionByIndex = function() end
  C_GossipInfo.GetOptions = function() return {} end
  C_GossipInfo.GetAvailableQuests = function() return {} end
  C_GossipInfo.GetActiveQuests = function() return {} end
  AGPS_NPC_NAME = nil
  local realName = UnitName
  UnitName = function(t) if t == "npc" then return AGPS_NPC_NAME end return realName(t) end
"""


def _game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start(pre=PRE)
    # (the game's rule, in the guides table: a secret value read or written as a key is an error)
    lua.execute("""
      AGPS_STRICT = function(t)
        return setmetatable(t, {
          __index = function(_, k) if issecretvalue(k) then error("attempt to index a table with a secret value") end end,
          __newindex = function(s, k, v)
            if issecretvalue(k) then error("attempt to index a table with a secret value") end
            rawset(s, k, v)
          end })
      end
    """)
    _strict_guides(lua)
    return lua, ns


def _strict_guides(lua):
    """Layers.lua's `guides` table (an upvalue of the SelectOption hook, shared with its event handler) made strict."""
    n = lua.eval("""(function()
      local n = 0
      -- (the hook: the wrapper's upvalue `fn`)
      local wrap = C_GossipInfo.SelectOption
      for i = 1, 20 do
        local name, fn = debug.getupvalue(wrap, i)
        if not name then break end
        if name == "fn" then
          for j = 1, 20 do
            local un, uv = debug.getupvalue(fn, j)
            if not un then break end
            if un == "guides" then debug.setupvalue(fn, j, AGPS_STRICT(uv)) n = n + 1 end
          end
        end
      end
      return n
    end)()""")
    assert n == 1, "Layers.lua's SelectOption hook (its guides table) not found"


def _inside_wailing_caverns(lua, ns):
    lua.execute("""
      IsInInstance = function() return true, "party" end
      GetInstanceInfo = function() return "Wailing Caverns", "party", 1, "Normal", 5, 0, false, 43, 5 end
      AGPS_MAP = 279; AGPS_POS = { -110.0, 250.0, 43 }
      AGPS_NPC_NAME = AGPS_SECRET -- (the Disciple of Naralex: his name hidden in the dungeon)
    """)
    ns.GPS.DungeonEntered()


def test_a_gossip_choice_in_a_dungeon_raises_no_error():
    """(failed before the fix: "attempt to index a table with a secret value" from Layers.lua's hook)"""
    lua, ns = _game()
    _inside_wailing_caverns(lua, ns)
    lua.execute('AGPS_FIRE("GOSSIP_SHOW")')
    lua.execute("C_GossipInfo.SelectOption(1)")  # ("Let the event begin!")
    lua.execute("C_GossipInfo.SelectOptionByIndex(1)")
    lua.execute('AGPS_FIRE("GOSSIP_CLOSED")')


def test_directions_marked_by_an_npc_with_a_hidden_name_raise_no_error():
    """(failed before the fix)"""
    lua, ns = _game()
    _inside_wailing_caverns(lua, ns)
    lua.execute('AGPS_FIRE("DYNAMIC_GOSSIP_POI_UPDATED")')
    lua.execute("C_GossipInfo.SelectOption(1)")


def test_a_guards_directions_are_still_looked_at_again_after_a_pick():
    # (a guard who has marked a place, asked again: the pick that ends the talk has its marker looked at again)
    lua, ns = _game()
    lua.execute('AGPS_NPC_NAME = "Orgrimmar Grunt"')
    lua.execute('AGPS_FIRE("DYNAMIC_GOSSIP_POI_UPDATED")')
    lua.execute("""
      AGPS_POI_CHECKS = 0
      local f = AGPS_NS.Layers.OnGossipPoi
      AGPS_NS.Layers.OnGossipPoi = function(...) AGPS_POI_CHECKS = AGPS_POI_CHECKS + 1 return f(...) end
      AGPS_AFTER = {}
      C_Timer.After = function(_, fn) AGPS_AFTER[#AGPS_AFTER + 1] = fn end
    """)
    lua.execute("C_GossipInfo.SelectOption(1)")
    lua.execute('AGPS_FIRE("GOSSIP_CLOSED")')
    lua.execute("for _, fn in ipairs(AGPS_AFTER) do fn() end")
    assert lua.eval("AGPS_POI_CHECKS") >= 1
    # (someone who never gave directions: nothing looked at)
    lua.execute('AGPS_NPC_NAME = "Innkeeper Gryshka"; AGPS_POI_CHECKS = 0; AGPS_AFTER = {}')
    lua.execute("C_GossipInfo.SelectOption(1)")
    lua.execute('AGPS_FIRE("GOSSIP_CLOSED")')
    lua.execute("for _, fn in ipairs(AGPS_AFTER) do fn() end")
    assert lua.eval("AGPS_POI_CHECKS") == 0


if __name__ == "__main__":
    pytest.main([__file__, "-q"])
