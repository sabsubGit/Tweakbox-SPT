Tweakbox @VERSION@
Small quality-of-life tweaks for SPT 4.1.x, built for low-grind Fika co-op.
Source and issues: https://github.com/sabsubGit/Tweakbox-SPT   (MIT licence)

WHAT IT DOES
  Server
    - New rifles: the Valmet RK 62 (black, "cheese grater" handguard, tube
      stock) and the modernised RK 62 M (olive green, optic rail on the dust
      cover, M-LOK handguard, flash hider that takes a suppressor). Both fire
      7.62x39 and take normal AK magazines, grips, stocks and muzzle devices.
      They come with their own parts: three grips, three handguards, two dust
      covers, a tube stock, the "waffle" magazine, two flash hiders and an
      RK 62 M suppressor. The RK 62 M handguard, flash hider and suppressor
      also come in black, and the RK 62 forward rail mount clamps on the side
      rail and puts a Picatinny rail ahead of the rear sight for most sights.
      The grips, magazine and flash hiders fit other 7.62 AKs too. Skier sells
      the rifles and every part (loyalty levels 2-4; the RK 62 M comes in the
      Finnish army setup: Aimpoint Micro H-2, a front grip and a Magpul stock).
      Side-rail sights that poked through the RK's dust cover no longer fit
      it. With
      Acid's Progressive Bot System (APBS) and its modded-weapon import switched
      on, PMCs carry them too. Players joining a host get the models and
      textures from the host's server automatically.
    - KS-23M shotgun can be bought on the flea market at any level.
    - Jaeger sells the white 26x75mm flare-gun cartridge and the white RSP-30
      handheld flare for cash (loyalty level 1), and the green 26x75mm cartridge
      (loyalty level 2). Flea prices for the two whites are lowered to match.
    - The white flare-gun cartridge stacks to 5 and is found in packs of 1-5.
    - Thermal optics and top-tier armour/helmets can rarely be found in weapon
      crates, safes and PMC bodies.
    - New drink: IDEA ISKUB lingonberry soda (+80 hydration, no energy). It is
      found wherever water bottles and kvass are (loose loot, containers, scav
      and PMC inventories), sold on the flea, and Therapist trades one for a
      medical bloodset at loyalty level 3. Players joining a host get its model
      and textures from the host's server automatically.
    - Peacekeeper sells the Peltor TEP-300 tactical earplug (Coyote Brown) for
      $315 at loyalty level 3 (otherwise no trader sells it for money).
  Client
    - White (illumination) flares burn for 65 seconds from the SP-81 flare gun
      and 80 seconds for the single-use handheld flare, instead of 20.
      Red, green, yellow and acid-green signal flares are unchanged.
    - White flares are now parachute flares: after ignition they brake and
      drift down slowly (about 1 m/s instead of 7), and their light is a wide
      spotlight pointing straight down. The game normally switches a flare's
      light off beyond ~30 m from the camera; that limit is raised for these
      flares only. A wide point "fill" light sits next to the spotlight so
      trees and walls to the sides light up as the flare drops. On landing the
      flare goes back to a normal point light. The light wavers slightly like
      a burning flare (strength and speed are adjustable, 0 = steady). The
      bright glow no longer cuts off and relights every 20 seconds - it now
      stays lit for however long the flare actually burns.
    - A magazine's "Load ammo" menu shows each round's penetration in brackets,
      coloured by the armour class it beats: red under 20, orange 20+, yellow
      30+, green 40+, blue 50+, purple 60+.
    - FPV drone strikes: on Customs, Woods, Shoreline, Lighthouse, Reserve and
      Streets, a raid gets 0-2 kamikaze drones, never in its first 5 minutes.
      You hear the drone buzz in from far away; it circles you for a few
      seconds and then dives at you. It goes off like an RGN impact grenade.
      It only goes after a player who is outdoors under open sky - get under
      a roof and it hits the roof instead. One hit from any gun brings it
      down (it falls and goes off where it lands). Carry the signal detector
      ("The Eye") and you get a warning about 30 seconds before it arrives.
      Co-op: everyone sees and hears the same drone, it can come for anyone
      in the group who is outside, and anyone can shoot it down. The host's
      settings decide how many drones come and when. Everyone in the group
      needs the same Tweakbox version.
    - Spread-out spawns (counts only for the host, who spawns the bots): PMC
      groups start from any PMC or player spawn point on the map, at least
      150 m from human players and 90 m from other groups, instead of piling
      into a few fixed spots - and PMC waves that never spawned at all on
      some maps now do. Rogue, raider and boss groups no longer stack on the
      same spawn point. Bot PMCs that spawned on a player spawn point no
      longer stand frozen for the whole raid, and PMC followers join their
      leader instead of spawning far away minutes later.
    - Edit Build and weapon modding screens: hold the left mouse button on the
      background and move the mouse to turn the weapon, for setups where the
      game's own drag-to-rotate does nothing (the arrow keys work too).

INSTALL (drag and drop)
  1. Copy the BepInEx and SPT folders from this zip into your SPT game folder
     (the one containing EscapeFromTarkov.exe). Accept "merge" / "replace".
  2. EVERY player needs the client plugin:  BepInEx/plugins/TweakboxClient
     Without it that player's white flares just burn the normal 20 seconds.
  3. ONLY the person running the server (the Fika host) needs the server mod:
     SPT/user/mods/Tweakbox
     Players who only join a host do not need it - the host's server sends them
     the trader stock, prices and loot.
  4. Start the server once, then the game.
  If your server folder is not called "SPT" (for example "SPT_Runtime"), put the
  Tweakbox folder in the user/mods folder inside it.

SETTINGS
  Server: SPT/user/mods/Tweakbox/config.json - every feature has an "enabled"
          switch, and a bad entry is skipped with a warning in the server log
          instead of stopping the server. Back this file up before upgrading.
  Client: BepInEx/config/com.local.tweakbox.client.cfg (created on first launch),
          or press F12 in game. Sections "Flares", "White Flare - Descent" and
          "White Flare - Light": burn time, descent speed, spotlight angle, range,
          brightness, visible distance, fill light and shadows. Turn "Slow Descent"
          and "Downward Spotlight" off for the vanilla behaviour. "Ammo Labels"
          turns the penetration labels off. "FPV Drones": on/off, most drones
          per raid, the earliest minute and the buzz volume. "Spawns": the
          spawn spreading and its distances. "Interface": the drag-to-rotate
          fix.

UPGRADING
  Replace BepInEx/plugins/TweakboxClient/TweakboxClient.dll (everyone).
  Host: replace Tweakbox.dll, config.json, the bundles folder and bundles.json
  in SPT/user/mods/Tweakbox. The new rifles, their parts and Skier's offers
  are all in config.json - if you changed your old copy, redo those changes in
  the new one rather than keeping the old file, or the rifles will not exist.

UNINSTALL
  First sell or discard every IDEA ISKUB soda and every RK 62 / RK 62 M rifle,
  part and magazine: a profile still holding one is marked invalid by the
  server once the mod is gone. Then delete
  BepInEx/plugins/TweakboxClient and SPT/user/mods/Tweakbox.
