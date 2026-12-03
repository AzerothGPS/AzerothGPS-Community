"""Each option's spec, for the "New" tags' check (item 196, Kooki3z 2026-12-01: "make sure any new options are getting
the New label notification"): the setting's default (Core.lua's DEFAULTS), and for its control in Options its range (a
slider's min and max) and its choices (a choice's or a dropdown's values). Read from the addon under the game harness.

`tests/data/options_release.json` holds the last release's specs; test_new_tags.py fails when an option is new or its
default, range or choices changed since then and O.NEW_TAGS doesn't tag it with the coming release (or later). After a
release, write the snapshot again from the released tag:

    git worktree add --detach <dir> v<released>
    cd <dir>/app && python -m azerothgps.optionspec <path to tests/data/options_release.json> <released> <next>
"""

from __future__ import annotations

import json
import sys

_PROBE = r'''
function(ns)
  local out = {}
  local function val(v)
    local t = type(v)
    if t == "number" or t == "string" or t == "boolean" then return v end
    if t == "table" then
      local keys = {}
      for k in pairs(v) do keys[#keys + 1] = tostring(k) end
      table.sort(keys)
      local parts = {}
      for _, k in ipairs(keys) do
        local x = v[k]
        if x == nil then x = v[tonumber(k)] end
        parts[#parts + 1] = k .. "=" .. tostring(type(x) == "table" and "{...}" or x)
      end
      return "{" .. table.concat(parts, ",") .. "}"
    end
    return nil
  end
  for k, v in pairs(ns.DEFAULTS.gps or {}) do
    if type(k) == "string" then out[k] = { default = val(v) } end
  end
  for _, e in ipairs(ns.Options.settingControls or {}) do
    if not e.mirror then
      local c = e.control
      local s = out[e.key] or {}
      out[e.key] = s
      s.control = true
      if type(c) == "table" then
        local sl = rawget(c, "slider")
        local mm = type(sl) == "table" and rawget(sl, "_minmax")
        if type(mm) == "table" then s.min, s.max = mm[1], mm[2] end
        local vals = {}
        for i = 1, 40 do
          local b = rawget(c, i)
          if type(b) ~= "table" then break end
          if b.value ~= nil then vals[#vals + 1] = tostring(b.value) end
        end
        local opts = rawget(c, "options") or rawget(c, "agpsOptions")
        if #vals == 0 and type(opts) == "table" then
          for _, o in ipairs(opts) do
            if type(o) == "table" and o.value ~= nil then vals[#vals + 1] = tostring(o.value) end
          end
        end
        if #vals > 0 then s.choices = table.concat(vals, "|") end
      end
    end
  end
  return out
end'''


def specs(lua, ns) -> dict:
    """{key: {"control": True?, "default": ..., "min", "max", "choices": "a|b"}} (Options built)."""
    ns.Options.Show()
    t = lua.eval(_PROBE)(ns)
    out = {}
    for k in t.keys():
        v = t[k]
        out[str(k)] = {str(a): v[a] for a in v.keys() if not hasattr(v[a], "keys")}
    return out


def compared(spec: dict) -> dict:
    """The parts of a spec the check compares (a control's options only)."""
    return {k: spec.get(k) for k in ("default", "min", "max", "choices")}


def main(argv: list[str]) -> int:
    path, released, coming = argv
    from .gameharness import start
    lua, ns = start()
    data = {"release": released, "next": coming, "options": specs(lua, ns)}
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=1, sort_keys=True)
        f.write("\n")
    print(f"{len(data['options'])} options of {released} written to {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
