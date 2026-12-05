-- Others heard (1.4.6.2; docs/volunteers.md section 9). V.OnHeard(sender, kind, zone) is called for each "C" / "S"
-- heard (a Collector's or Scanner's announcement, or a volunteer known by its hand-off: its map, when known) and for
-- each "H" a 1.4.6 client still sends (its version in place of the map), while the player is a volunteer. It does
-- nothing here: the H hello isn't used, and AzerothGPS shows nothing about other players.
local _, ns = ...
local V = ns.Volunteers
if not V then return end

function V.OnHeard(sender, kind, zone) end
