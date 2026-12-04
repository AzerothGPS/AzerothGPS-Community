-- Other AzerothGPS players heard (1.4.6.2, Kooki3z 2026-12-04: the hello, the players' icons and the newer-version
-- notice taken out of the addon). Nothing is said by a player who isn't a volunteer, nothing is drawn on other players,
-- and a hello ("H") from an older build is ignored. The volunteers' own messages (VolunteersComm.lua: the "C" / "S"
-- announcements, the hand-offs and their answers) are as they were.
--
-- V.OnHeard(sender, kind, zone): called for each "H", "C" or "S" message heard while listening (V.Listening: while a
-- volunteer), with the sender as the game gives it, the kind's letter and the zone it said (nil for "H"). It does
-- nothing here; another addon may set it. Names stay in memory only, never saved.
local _, ns = ...
local V = ns.Volunteers
if not V then return end

function V.OnHeard() end
-- Hearing other volunteers: while a volunteer (the hand-offs).
function V.Listening() return V.On() end
