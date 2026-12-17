-- What the AzerothGPS Collector app last uploaded (1.4.10, item 267). The app writes this whole file over after each
-- upload it makes, as
--   AzerothGPS_CollectorApp = { lastUpload = <unix time>, through = <unix time>, store = "<AzerothGPS_Collected.sid>" }
-- (`through`: every collected record last seen by then went in an upload as it is now; `store`: whose collected data
-- that was). Collector 0.1.10 and up add `stores = { ["<sid>"] = { lastUpload, through }, ... }`, one per account
-- uploaded (the top level is then the account saved last). The addon only reads it (Volunteers.lua's V.AppSeen), as this file loads at login or a /reload: the
-- upload reminder isn't due after a recent upload, and the sweep drops records already uploaded. Shipped as this
-- empty stub, listed in the toc so the game loads the app's copy too (a new file only loads after the game restarts);
-- installs never write over the app's copy (agps install-addon).
if type(AzerothGPS_CollectorApp) ~= "table" then AzerothGPS_CollectorApp = {} end
