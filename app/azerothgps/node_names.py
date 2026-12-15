"""The herbs' and veins' names in each client language (reported 2026-12-15 from a German client: Find Herbs and Ore
listed "Copper Vein  ore, none known" above "Kupfervorkommen  ore, 153 known" and "Mageres Kupfervorkommen", the same
for Tin): Data/NodeNames.lua, { [locale] = { [English] = { name, other names... } } }, the client's own kept at load.

Layers.lua keys every node table by its English name (KNOWN_NODES, NODE_SKILL, NODE_ITEMS, NODE_VARIANTS); a German
client names its nodes in German (learned from their tooltips), so those never met the English ones: the English
name was a row of its own, a variant wasn't grouped, the skill a German name needs was read as 1.

From AzerothCore's `gameobject_template_locale` (GPL-2, data/thirdparty/azerothcore, never committed) by the entries
the CMaNGOS classic dump (data/thirdparty/cmangos-classic-db) names as each KNOWN_NODES name (gathering nodes, type 3),
for deDE, esES, esMX, frFR, koKR, ruRU, zhCN and zhTW; ptBR and itIT have none there (itIT's game text is the English).
AzerothCore's are the names of an older client: today's client renamed some (deDE "Kupferader" is "Kupfervorkommen"
now, as a German player's window showed), so HAND adds the names seen on WoW Forever's clients, shown first; the
older ones stay too (any of them is the same node). A name two English nodes share is left out.

`agps node-names` reports; `--write` writes the file.
"""
from __future__ import annotations

import gzip
import re
from collections import Counter, defaultdict
from pathlib import Path

from .hostile import DUMP, _rows as _dump_rows
from .npc_names import _rows
from .paths import ADDON_DIR

LAYERS_LUA = ADDON_DIR / "Layers.lua"
OUT = ADDON_DIR / "Data" / "NodeNames.lua"
LOCALES = ("deDE", "esES", "esMX", "frFR", "koKR", "ruRU", "zhCN", "zhTW")
SOURCE = Path("thirdparty") / "azerothcore" / "gameobject_template_locale.sql"

# The names WoW Forever's clients use where AzerothCore's older ones differ, and its own nodes (Poor Copper Vein,
# Stunted Silverleaf: not in either dump). deDE: every vein is a "Vorkommen" now ("Kupfervorkommen", "Zinnvorkommen"
# and "Mageres Kupfervorkommen" from the German player's window, 2026-12-15).
HAND = {
    "deDE": {
        "Copper Vein": ["Kupfervorkommen"], "Poor Copper Vein": ["Mageres Kupfervorkommen"],
        "Tin Vein": ["Zinnvorkommen"], "Silver Vein": ["Silbervorkommen"], "Gold Vein": ["Goldvorkommen"],
        "Small Thorium Vein": ["Kleines Thoriumvorkommen"], "Rich Thorium Vein": ["Reiches Thoriumvorkommen"],
        "Ooze Covered Silver Vein": ["Schlammbedecktes Silbervorkommen"],
        "Ooze Covered Gold Vein": ["Schlammbedecktes Goldvorkommen"],
        "Ooze Covered Thorium Vein": ["Schlammbedecktes Thoriumvorkommen"],
        "Ooze Covered Rich Thorium Vein": ["Schlammbedecktes reiches Thoriumvorkommen"],
        "Hakkari Thorium Vein": ["Thoriumvorkommen der Hakkari"],
        "Indurium Mineral Vein": ["Induriummineralvorkommen"],
    },
}


def known_nodes(layers_lua: Path = LAYERS_LUA) -> dict[str, str]:
    """Layers.lua's KNOWN_NODES: { English name: "ore" / "herb" }."""
    text = layers_lua.read_text(encoding="utf-8")
    body = re.search(r"Lay\.KNOWN_NODES = \{(.*?)\n\}", text, re.S).group(1)
    out = {}
    for kind, names in re.findall(r"(ore|herb) = \{(.*?)\}", body, re.S):
        for n in re.findall(r'"([^"]+)"', names):
            out[n] = kind
    return out


def build(data_dir: Path, layers_lua: Path = LAYERS_LUA) -> tuple[dict, dict]:
    """{ locale: { English: [names, the one to show first] } }, and a report."""
    nodes = known_nodes(layers_lua)
    txt = gzip.open(data_dir / DUMP, "rt", encoding="utf-8", errors="replace").read()
    entries = defaultdict(list)
    for r in _dump_rows(txt, "gameobject_template"):
        if r["name"] in nodes and str(r["type"]) == "3":
            entries[int(r["entry"])].append(r["name"])
    seen = defaultdict(lambda: defaultdict(Counter))  # locale -> English -> Counter(name)
    for v in _rows(data_dir / SOURCE, "gameobject_template_locale", 3):
        if len(v) < 3 or not v[0] or v[1] not in LOCALES:
            continue
        for en in entries.get(int(v[0]), ()):
            name = (v[2] or "").strip()
            # (AzerothCore's dump has a doubled quote here and there, "Arthas'' Tränen": its own escaping's slip)
            if name and name != en and "''" not in name and '"' not in name and "\\" not in name:
                seen[v[1]][en][name] += 1
    out, report = {}, {"English nodes": len(nodes), "with entries": len({n for e in entries.values() for n in e})}
    for loc in LOCALES:
        names = {}
        for en in nodes:
            lst = list(HAND.get(loc, {}).get(en, []))
            lst += [n for n, _ in sorted(seen[loc][en].items(), key=lambda kv: (-kv[1], kv[0])) if n not in lst]
            if lst:
                names[en] = lst
        # (a name two nodes share says neither: left out of both)
        owner = Counter(n for lst in names.values() for n in set(lst))
        shared = sorted(n for n, c in owner.items() if c > 1)
        for en in list(names):
            names[en] = [n for n in names[en] if owner[n] == 1]
            if not names[en]:
                del names[en]
        out[loc] = names
        report[loc] = f"{len(names)} nodes" + (f", left out (shared): {', '.join(shared)}" if shared else "")
    return out, report


def lua_text(names: dict) -> str:
    """Data/NodeNames.lua."""
    def q(s):
        return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'

    out = ["-- GENERATED by `agps node-names --write`. Do not edit by hand.",
           "-- The herbs' and veins' names in each client language: { [English] = { shown, other names... } }, from",
           "-- AzerothCore's gameobject_template_locale (https://github.com/azerothcore/azerothcore-wotlk, GPL-2) and the",
           "-- names WoW Forever's clients use (app/azerothgps/node_names.py's HAND, shown first). Only the client's own",
           "-- language is kept (ns.NodeNamesLoc, read by Layers.lua); itIT, ptBR and English have none.",
           "local _, ns = ...",
           "local all = {"]
    for loc in sorted(names):
        out.append(f"  {loc} = {{")
        for en in sorted(names[loc]):
            out.append(f"    [{q(en)}] = {{ {', '.join(q(n) for n in names[loc][en])} }},")
        out.append("  },")
    out += ["}", "ns.NodeNamesLoc = GetLocale and all[GetLocale()] or nil"]
    return "\n".join(out) + "\n"
