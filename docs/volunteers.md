# Data volunteers (AzerothGPS 1.4.6)

The data volunteers fill in what our data lacks, such as WoW Forever's own NPCs and places that are on no server dump.
Everything is passive: AzerothGPS only notes what the player's own client already shows them. Nothing is clicked,
targeted or moved for them. The code is in `Volunteers.lua`, `VolunteersComm.lua`, `VolunteersPlaces.lua`,
`VolunteersFlips.lua` and `VolunteersRange.lua`.

## 1. Roles

- **Scanner** (the default since Kooki3z 2026-12-02): notes NPCs and places and hands them to a Collector nearby, in
  game.
- **Collector**: a Scanner that also keeps nearby Scanners' notes and sends them to us, from the website
  (azerothgps.com/contribute) or the AzerothGPS Collector app.
- **Neither**: nothing is scanned, sent or kept.

A new install starts as Scanner. Test builds saved "none" for everyone, so a one-time move (`db.volunteerScanner146`)
switches a saved "none" to Scanner in every profile, unless a pick is known (`db.volunteerPicked`). The setup's
volunteers page is then shown once more, with Scanner picked. From then on Neither is the player's own choice and is
kept.

## 2. What's collected

- NPCs: their sightings and their own fields (title, type, classification, levels seen, what their windows show).
- Objects: crafting stations, mailboxes, meeting stones, portals, moonwells, braziers, barber chairs and guild vaults.
  Never a camp's (WoW Forever's Camping: set down by a player, gone when they leave).
- NPCs worth their own line: rares, bosses, elites, flight masters, spirit healers, innkeepers, guards, librarians
  (kind `library`: WoW Forever's library books are turned in to them) and barbers.
- Links: a portal or an instance's door, from where to where.
- Route flips: places where a followed route turned back, a possible floor issue.

Never collected: players, chat, the player's names, guild, realm, items or finds.
Library books are never collected either: like herbs, ore and pins, each is a player's own find (once per
character). Only where they are turned in (the librarians) is collected.

The title is the tooltip's subtitle line only: the line between the name and the level line. A level line is never a
title. Level lines are recognized by the game's own level templates in the client's language (`TOOLTIP_UNIT_LEVEL`,
`UNIT_LEVEL_TEMPLATE` and the like), by "??", and by a classification in parentheses such as "(Elite)" or "(Rare)".
Kooki3z's live data had "Level ?? (Elite)" saved as an Arcane Sentry's title, which is what this fixes.

## 3. Where a sighting is (Kooki3z 2026-12-02)

Each sighting is a typed record `"n"` (`V.Sight`), kept in `records` beside an older build's plain records. It
carries:

- `cont`: UnitPosition's instance id.
- `map`: the game's map id (`C_Map.GetBestMapForUnit("player")`). Dalaran is its own map on WoW Forever: its
  spots are near 0,0 with instance 0, so the instance alone isn't a place.
- `zone` and `sub`: the zone text (else the map's name) and the subzone text (else the minimap's, when it differs).
- `z` and `zsrc`: the height AzerothGPS believes the player is at, and where it comes from:
  - `floor`: the floor followed (`Nav.FollowedZ`).
  - `grid`: the world grid's floor indoors.
  - `ground`: the map's ground, outdoors only.

  UnitPosition's own z is never used, because WoW Forever always gives 0. With no floor known there, z is left out.
- `io`: indoors (`"in"`) or outdoors (`"out"`).
- `prec`: the precision, in yards.

The import (`agps volunteers import`) keys places by NPC, instance and map. It carries `zone`, `sub`, `zsrc` and `io`
into the report.

## 4. Precision

A sighting saves the player's spot, so its precision is how near the NPC was, from the tightest check that answers
"in range" (`V.Precision`):

- **A window open with the NPC** (merchant, gossip, trainer, flight map, quest): the game's talk range, **5 yd**. This
  is the common precise case: a volunteer who talks to NPCs gives the best spots.
- **Interact checks** (`CheckInteractDistance`, the classic client's distances): 3 is about 10 yd, 2 about 11 yd and
  4 about 28 yd.
- **The character's spells' ranges** (section 5), when one is tighter.
- Otherwise 40 yd (nameplate range).

The most precise sighting in a 20 yd cell is kept.

## 5. Rings walked past (`VolunteersRange.lua`)

Kooki3z asked for spell range to pin down NPC spots. The game gives no NPC's position, only whether it's within a
distance of the player.

**The ladder.** The available distances, nearest first:

- The interact checks.
- Every known spell with a range and no minimum (`IsSpellInRange` or `C_Spell.IsSpellInRange`). A hostile NPC answers
  attacks; a friendly one answers heals and buffs. A spell that doesn't apply to the unit answers nothing and is
  skipped.

A spell's range reaches past the centers by about 1.5 yd (`RANGE_REACH`, the two bodies' size). The ladder is rebuilt
when the spells change (`SPELLS_CHANGED`).

**Sampling.** While an NPC stays targeted, under the mouse, or has its window open, the ladder is checked
`RANGE_EVERY` (0.25 s), out of combat only. Each time a distance's answer changes, two observations are kept: the
player's spot before the change with the old answer, and the spot after it with the new answer. The NPC was inside
the ring around one spot and outside it around the other. Watching stops when the look ends, after `RANGE_FOR`
(30 s), in a fight, or when Neither is picked.

**Solving.** When the look ends, AzerothGPS runs a grid search over the smallest inside ring's square, narrowed by
the other inside rings:

1. Each candidate spot's misses (how far it falls outside an inside ring, or inside an outside ring) are squared and
   summed.
2. The spots within `RANGE_TOL` of the best are equally good.
3. The NPC's spot is their middle, and its precision is how far the farthest of them is from it.

A straight walk can't tell which side of the path the NPC is on, so the precision honestly says so. A walk that turns
pins it down: the test's walk-by finds it within 3 yd.

**Left out:**

- An NPC that moved during the look (`GetUnitSpeed`).
- Rings that disagree (inside rings that don't meet, or too much miss).
- A player who moved less than 3 yd.
- A solve far from the last one for that NPC (a patrol).

Only the client's own checks are used, each in a pcall. Where one answers nothing (we have no proof that
`IsSpellInRange` works on every unit on WoW Forever), the ladder is just shorter. Item ranges (`IsItemInRange`) are not
used, and `UnitInRange` only applies to party members.

## 6. Roaming: no "new spot" for an NPC about its own spots (Kooki3z 2026-12-02, item 214)

A sighting of an NPC we ship (Data/Npcs.lua, Data/Mobs.lua) is kept, and accepted by the import, only when it could
be a new spot. That means even the nearest place the NPC could be (the sighting's spot less its precision) is farther
than the NPC roams from every shipped spot of it on that map.

How far an NPC roams comes from the server snapshot's world database, read only (`npc_roam.py`'s `ROAM_SQL`, snapshot
`app/azerothgps/data/npc_roam.tsv`): the most any of its spawns wanders (`creature.wander_distance`), or for a patrol
the farthest node of its waypoint path from its spawn, plus 10 yd. An id the database has no row for roams 40 yd.
`agps npc-roam --write` bakes `Data/NpcRoam.lua` for the shipped ids, grouped by yards (about 28 KB). The addon reads
it the first time a volunteer sees a shipped NPC, and finds that NPC's own spots by its one line in the packed data,
never reading the whole file.

The rule is applied in three places, so old uploads are judged the same way:

- **The addon** (`V.Roaming`, in `V.Sight`): a roaming sighting is neither kept nor sent. The NPC's own fields are
  still noted.
- **The import** (`volunteers.mark_roaming`): such places go to the report's `roaming` list, never `accepted`.
- **The volunteers' dashboard**: it should call `npc_roam.new_spot(id, cont, x, y, prec, spots, npc_roam.roam_table())`
  in place of its fixed 40 yd.

## 7. Sending

A Scanner hands its notes to a Collector nearby by whisper. A Collector uploads its saved file on the website or with
the Collector app. Uploads headed `AGPSC2` carry typed records (`!n`, `!o`, `!u`, `!l`, `!f`), checked field by field
by the website's `/api/collect` (AzerothGPS-Website `lambda/report.py`, `COLLECT_TYPES`). The addon's `V.TYPES`, the
website's page, the Collector app and `app/azerothgps/volunteers.py` must be kept in step.

## 8. Import

`agps volunteers import FILES [--out report.json] [--min-reporters N]`. A place is accepted with at least
`volunteers.MIN_REPORTERS` independent reporters: **1 for now** (Kooki3z 2026-12-02: one sighting is enough until
there's the volume to ask 3 again; ask him before changing it). It's the one setting, also `--min-reporters`; every
output keeps each place's reporter count, so going back to 3 needs no new data. Reporters are
counted by the hashed tags, never by names. Its spot is the mean of its most precise sightings, and its height is
their median. Route flips are listed as "possible floor issues", never shipped.

## 9. Who uses AzerothGPS: the hello and the icons (Kooki3z 2026-12-02/03, items 212 and 217; `VolunteersHello.lua`)

**The hello.** Separate from volunteering, a player with "Let other AzerothGPS players see I use it" on
(Options > General, `helloShare`, **on by default**) sends `H\t<version>`. That is the version only, nothing else.
It goes on the hidden volunteers' channel and on GUILD / PARTY / RAID, at login and on entering a new zone. It goes
at most once every 5 minutes, and never in combat. A Neither player joins the channel for the hellos only. It still
sends and takes no world data: no notes, no hand-offs.

**Kinds.** Volunteers announce their kind every 5 minutes: a Collector `C\t<map>` (as before), and now a Scanner
`S\t<map>` too. A volunteer not heard again for two announcements counts as a plain user.

**The icons.** With "Show AzerothGPS icons on players" on (`playerIcons`, on by default), a player heard this session
gets an icon left of the name:

| Player | Icon |
|---|---|
| Collector | the AzerothGPS logo (`Media\CornerLogo<px>`, pixel for pixel) |
| Scanner | the GPS device (`Media\Device`) |
| AzerothGPS user, not a volunteer | the GPS device in gray |
| not heard, or their hello off | none |

Where the icons show:
- **Nameplate.** The icon goes on the base nameplate (`NAME_PLATE_UNIT_ADDED`, `C_NamePlate.GetNamePlateForUnit`), so
  Plater's and Platynator's plates get it too. Friendly *player* plates are given to addons in the open world when
  the player shows friendly nameplates (the `nameplateShowFriendlyPlayers` setting; the live client has it on, and
  Plater and Platynator style friendly players there). In dungeons, raids and battlegrounds the game keeps friendly
  plates from addons (a forbidden plate): no plate icon there. The earlier "no plate for a friendly NPC" finding on
  a test client was that client's `nameplateShowFriendlyNpcs` being off.
- **Target frame and mouseover tooltip.** Always, so the icon shows wherever a plate can't.

**Newer version.** A hello carrying a released version (exactly three numbers) newer than the player's own release
(its first three numbers: a test build 1.4.6.2 counts as 1.4.6) says once a session: "A newer AzerothGPS is out
(1.4.7). You have 1.4.6.2." Never with Quiet chat on. Heard names stay in memory only, never saved.
