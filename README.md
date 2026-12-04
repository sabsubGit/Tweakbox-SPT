# Tweakbox

A small collection of fun, low-grind tweaks for SPT (Single Player Tushonka) and Fika co-op.

> **Requirements**
> - SPT 4.1.x
> - Fika is optional – it works in single player and in co-op
> - No other mods needed

## What it adds and changes

### New guns
- **Valmet RK 62 and RK 62 M** – Finland's service rifle in two versions. The classic **RK 62**
  is black, with the "cheese grater" handguard and a tube stock. The modernised **RK 62 M** is
  olive green, with a rail for optics on the dust cover, an M-LOK handguard and a flash hider
  that takes a suppressor. Both fire 7.62x39 and take normal AK magazines, grips, stocks and
  muzzle devices.
- **Their own parts** – three grips (including the ribbed "bicycle" grip), three handguards,
  two dust covers, the tube stock, the "waffle" magazine, two flash hiders and an RK 62 M
  suppressor. The RK 62 M handguard, flash hider and suppressor also come in black. The parts
  swap between the two rifles, and the grips, the magazine and the flash hiders fit other
  7.62 AKs too.
- **RK 62 forward rail mount** – the Finnish side mount: it clamps on the side rail and puts a
  Picatinny rail in front of the rear sight, so most sights fit. Side-rail sights that used to
  poke through the dust cover no longer fit the RK.
- **Skier** sells the rifles and every part: the RK 62 and its classic parts at loyalty level 2,
  the RK 62 M (in the Finnish army setup: Aimpoint Micro H-2, a front grip and a Magpul stock)
  and its parts at level 3, and the suppressors at level 4.
- If you also run Acid's Progressive Bot System (APBS) with its modded-weapon import switched
  on, PMCs carry them too.

### New stuff
- **IDEA ISKUB lingonberry soda** – a brand new drink (+80 hydration). Find it wherever you'd
  find water bottles and kvass: loose on shelves, in containers, and on scavs and PMCs. It's also
  on the flea market, and Therapist trades one for a medical bloodset (loyalty level 3).
- **Ammo penetration at a glance** – when you right-click a magazine and choose *Load ammo*,
  each round shows its penetration value, coloured by how strong an armour it can beat:
  red (weak), orange, yellow, green, blue, purple (goes through almost anything).

### FPV drone strikes
- On **Customs, Woods, Shoreline, Lighthouse, Reserve and Streets** a raid can get up to two
  kamikaze drones, never in the first 5 minutes (and some raids get none).
- You'll hear it before you see it: the buzz fades in from far away, the drone circles you for a
  few seconds, then dives. It blows up like an RGN impact grenade.
- It only comes for players who are **outdoors under open sky**. Get under a roof and it hits
  the roof instead.
- **One hit brings it down** – it falls and goes off where it lands.
- Carry **The Eye** signal detector and you get a warning about 30 seconds before it arrives.
- Co-op: everyone sees and hears the same drone, it can come for anyone in the group who's outside, and anyone can
  shoot it down. The host's settings decide how many drones come and when. Everyone in the group needs the same
  Tweakbox version.
- Turn it off, or change how many drones come and when, under **FPV Drones** in F12.

### Better spawns (host only)
- **PMC groups spread out over the whole map** instead of piling into a few fixed spots – they
  start at least 150 m from players and 90 m from other groups. On some maps PMC waves that
  never showed up before now do.
- **Rogue, raider and boss groups** no longer all spawn on the same spot.
- Fixes bot PMCs that stood **frozen for the whole raid**, and PMC teammates that showed up far
  away minutes after their leader.
- Only the host's game spawns bots, so this only matters for whoever hosts. Settings under
  **Spawns** in F12.

### Better flares
- **White flares burn much longer** – 65 seconds from the flare gun and 80 seconds for the
  handheld flare, instead of 20. The coloured signal flares are unchanged.
- **White flares are now parachute flares** – they drift down slowly and light up a wide area
  below them like a real illumination flare, with a slight flicker. You can actually use them
  to light up a night raid now.

### Small fixes
- **Turn your gun with the mouse** in the Edit Build and weapon modding screens again – hold the
  left button on the background and move the mouse (for setups where the game's own drag does
  nothing; the arrow keys work too).

### Traders and flea market
- **Jaeger** sells white flare cartridges and white handheld flares for cash, and the green
  flare cartridge (used for flare extracts) at loyalty level 2.
- **Peacekeeper** sells the Peltor TEP-300 earplugs for dollars at loyalty level 3 (otherwise
  no trader sells them for money).
- **KS-23M shotgun** can be bought on the flea market.
- Cheaper white flares on the flea, and white flare cartridges stack up to 5.

### Loot
- **Thermal scopes and top-tier armour and helmets** can (rarely) be found in weapon crates,
  safes and on PMC bodies, instead of never.

## Installing

1. Download the latest zip from the [Releases](https://github.com/sabsubGit/Tweakbox-SPT/releases) page.
2. Copy the `BepInEx` and `SPT` folders from the zip into your SPT game folder and allow it to
   merge/replace.
3. **Everyone** in your group needs the `BepInEx` part. **Only the person hosting the server**
   needs the `SPT` part – the new guns' and the soda's models and textures are sent to everyone
   else automatically.

Most things can be tweaked: flares, drones and spawns in-game with **F12**, everything else in
`SPT/user/mods/Tweakbox/config.json`.

Uninstalling: sell or throw away any Iskub sodas and every RK 62 rifle, part and magazine first,
then delete the two Tweakbox folders.

---

<sub>For modders: `./package.sh` builds the release zip. The client compiles against game
assemblies that are not in this repo; point the `Assembly-CSharp` reference in
`Client/TweakboxClient.csproj` at your own `EscapeFromTarkov_Data/Managed` first.</sub>
