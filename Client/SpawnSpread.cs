using System;
using System.Collections.Generic;
using System.Linq;
using BepInEx.Configuration;
using Comfort.Common;
using EFT;
using EFT.Game.Spawning;
using HarmonyLib;
using UnityEngine;

namespace TweakboxClient;

// Spreads bot group spawns over the map. Only does anything where bots are spawned (single player, or the Fika host).
//
// Vanilla (0.16.9): a PMC "boss" wave picks one random zone from its BossZone list, then the zone's BotPmc point farthest
// from human players, and the whole group appears on that one point. Maps have only 12-32 BotPmc points (Reserve: 12,
// 3 of them in the vehicle depot), points stay blocked for a while after use, and the zone is chosen without looking at
// where players are - so groups stack on the same few points, appear on top of players who are in that zone, or fail
// to spawn at all. Rogue / raider / boss groups take the Boss point nearest the zone's fixed boss position, so every
// group sent to one zone gets the same point (Lighthouse rework: four rogue groups on one spot).
//
// Here: a PMC group starts from any Player or BotPmc spawn point on the map (150-300 per map), away from human players
// and from other recent group spawns; the wave is pointed at that point's zone so group and zone match. Boss-type groups
// skip a Boss point another group took in the last few minutes (their own support escorts still spawn beside them).
internal static class SpawnSpread
{
    internal static ConfigEntry<bool> SpreadPmc;
    internal static ConfigEntry<bool> UsePlayerPoints;
    internal static ConfigEntry<float> MinPlayerDistance;
    internal static ConfigEntry<float> MinGroupDistance;
    internal static ConfigEntry<bool> SpreadBosses;
    internal static ConfigEntry<float> ReuseCooldown;
    internal static ConfigEntry<bool> LogSpawns;

    // Chosen point for a PMC wave between the TrySpawn prefix and the spawn point selection it triggers.
    internal static readonly Dictionary<BotCreationData, (ISpawnPoint Point, BotZone Zone)> Pending = new();
    internal static readonly List<(Vector3 Pos, float Time)> RecentGroups = new();
    internal static readonly Dictionary<string, float> UsedBossPoints = new();
    // Points this mod put a PMC group's leader on (id -> time), so the followers may join it there (PmcFollowerPointPatch).
    internal static readonly Dictionary<string, float> GroupPoints = new();
    internal static readonly HashSet<BotCreationData> LoggedFollowers = new();
    private static int _raidKey;

    internal static void Bind(ConfigFile config)
    {
        const string s = "Spawns";
        SpreadPmc = config.Bind(s, "Spread PMC Spawns", true, new ConfigDescription(
            "PMC groups start from any PMC or player spawn point on the map, away from human players and from other groups, " +
            "instead of a few fixed points per zone. Only the host (or single player) spawns bots, so only the host's setting counts.", null,
            new ConfigurationManagerAttributes { Order = 6 }));
        UsePlayerPoints = config.Bind(s, "Use Player Spawn Points", true, new ConfigDescription(
            "Also let PMC groups start from the entry points human PMCs spawn on, like real players. Off = only the map's few bot PMC points.", null,
            new ConfigurationManagerAttributes { Order = 5 }));
        MinPlayerDistance = config.Bind(s, "Min Distance From Players (m)", 150f, new ConfigDescription(
            "A PMC group never starts closer than this to a human player (relaxed step by step on small maps if nothing is free).",
            new AcceptableValueRange<float>(30f, 500f), new ConfigurationManagerAttributes { Order = 4 }));
        MinGroupDistance = config.Bind(s, "Min Distance Between Groups (m)", 90f, new ConfigDescription(
            "A PMC group never starts closer than this to where another PMC group started in the last 10 minutes.",
            new AcceptableValueRange<float>(0f, 400f), new ConfigurationManagerAttributes { Order = 3 }));
        SpreadBosses = config.Bind(s, "Spread Boss And Rogue Spawns", true, new ConfigDescription(
            "Rogue, raider and boss groups don't reuse a spawn point another group took recently (stops whole groups stacking on one spot).", null,
            new ConfigurationManagerAttributes { Order = 2 }));
        ReuseCooldown = config.Bind(s, "Boss Point Reuse Cooldown (s)", 300f, new ConfigDescription(
            "How long a boss spawn point counts as taken.", new AcceptableValueRange<float>(0f, 1800f),
            new ConfigurationManagerAttributes { Order = 1 }));
        LogSpawns = config.Bind(s, "Log Spawns", true, new ConfigDescription(
            "Write every group spawn this changes to the BepInEx log (point, zone, distance to the nearest player and group).", null,
            new ConfigurationManagerAttributes { Order = 0 }));
    }

    // Forget the previous raid's spawns once a new GameWorld exists.
    internal static void NewRaidCheck()
    {
        int key = Singleton<GameWorld>.Instance != null ? Singleton<GameWorld>.Instance.GetHashCode() : 0;
        if (key == _raidKey) return;
        _raidKey = key;
        Pending.Clear(); RecentGroups.Clear(); UsedBossPoints.Clear(); NavCache.Clear(); CoreCache.Clear();
        GroupPoints.Clear(); LoggedFollowers.Clear();
    }

    // The core point (patrol graph node) nearest to a spot that a bot can walk to AND back from - the same test the game's
    // own AICorePointHolder.GetAnyPointToConnect uses - else simply the nearest one. Cached per spot for the raid, so a
    // group of four on one point costs one search.
    private static readonly Dictionary<Vector3Int, (AICorePoint Point, bool Reachable)> CoreCache = new();
    internal static AICorePoint NearestCorePoint(List<AICorePoint> all, Vector3 pos, out bool reachable)
    {
        NewRaidCheck();
        var key = Vector3Int.RoundToInt(pos);
        if (CoreCache.TryGetValue(key, out var hit) && hit.Point != null) { reachable = hit.Reachable; return hit.Point; }
        reachable = false;
        if (all == null || all.Count == 0) all = AICorePointHolder.GetAllTestObjects(true);
        var near = all?.Where(c => c != null).OrderBy(c => (c.Position - pos).sqrMagnitude).Take(6).ToList();
        if (near == null || near.Count == 0) return null;
        Vector3 from = Snap(pos);
        AICorePoint best = near[0];
        foreach (AICorePoint c in near)
        {
            Vector3 to = Snap(c.Position);
            if (Path(from, to) && Path(to, from)) { best = c; reachable = true; break; }
        }
        CoreCache[key] = (best, reachable);
        return best;

        static Vector3 Snap(Vector3 p) => UnityEngine.AI.NavMesh.SamplePosition(p, out UnityEngine.AI.NavMeshHit h, 4f, UnityEngine.AI.NavMesh.AllAreas) ? h.position : p;
        static bool Path(Vector3 a, Vector3 b)
        {
            var path = new UnityEngine.AI.NavMeshPath();
            return UnityEngine.AI.NavMesh.CalculatePath(a, b, UnityEngine.AI.NavMesh.AllAreas, path) && path.status == UnityEngine.AI.NavMeshPathStatus.PathComplete;
        }
    }

    internal static string RaidClock() =>
        _raidStart < 0f ? "pre" : $"{(int)((Time.time - _raidStart) / 60f)}:{(int)((Time.time - _raidStart) % 60f):00}";

    // Is there walkable ground (the bots' navigation mesh) within a few metres of this point? Keeps PMC groups off spawn
    // points that lie outside the playable map - the Interchange rework is a test build where players sometimes spawn outside.
    private static readonly Dictionary<string, float> NavCache = new();
    internal static float NavDistance(Vector3 pos)
    {
        return UnityEngine.AI.NavMesh.SamplePosition(pos, out UnityEngine.AI.NavMeshHit hit, 4f, UnityEngine.AI.NavMesh.AllAreas)
            ? Vector3.Distance(pos, hit.position) : float.MaxValue;
    }
    internal static bool OnNavMesh(ISpawnPoint sp)
    {
        if (!NavCache.TryGetValue(sp.Id, out float d)) NavCache[sp.Id] = d = NavDistance(sp.Position);
        return d <= 2.5f;
    }

    internal static List<Player> AlivePlayers()
    {
        var world = Singleton<GameWorld>.Instance;
        return world?.AllAlivePlayersList?.Where(p => p != null && p.HealthController != null && p.HealthController.IsAlive).ToList() ?? new List<Player>();
    }

    internal static float MinDistance(Vector3 point, IEnumerable<Vector3> others)
    {
        float best = float.MaxValue;
        foreach (var o in others) best = Mathf.Min(best, Vector3.Distance(point, o));
        return best;
    }

    // Every line also goes to BepInEx/Tweakbox/spawn-log.txt, which (unlike LogOutput.log) survives game restarts, so any raid
    // can be checked afterwards. Lines carry the time into the raid; a header marks each raid start. Over ~5 MB the file is
    // moved to spawn-log.old.txt and a new one is started.
    private static string _logPath;
    private static float _raidStart = -1f;
    internal static void Log(string message)
    {
        if (!LogSpawns.Value) return;
        TweakboxClientPlugin.Log.LogInfo("Spawns: " + message);
        WriteFile($"[{RaidClock(),5}] {message}");
    }
    internal static void RaidHeader(string map, IEnumerable<string> players)
    {
        _raidStart = Time.time;
        if (LogSpawns.Value) WriteFile($"\n===== {DateTime.Now:yyyy-MM-dd HH:mm} {map} raid start - players: {string.Join(", ", players)}");
    }
    private static void WriteFile(string line)
    {
        try
        {
            if (_logPath == null)
            {
                string dir = System.IO.Path.Combine(BepInEx.Paths.BepInExRootPath, "Tweakbox");
                System.IO.Directory.CreateDirectory(dir);
                _logPath = System.IO.Path.Combine(dir, "spawn-log.txt");
                if (System.IO.File.Exists(_logPath) && new System.IO.FileInfo(_logPath).Length > 5_000_000)
                {
                    string old = System.IO.Path.Combine(dir, "spawn-log.old.txt");
                    if (System.IO.File.Exists(old)) System.IO.File.Delete(old);
                    System.IO.File.Move(_logPath, old);
                }
            }
            System.IO.File.AppendAllText(_logPath, line + Environment.NewLine);
        }
        catch { }                                                          // logging must never break spawning
    }
}

[HarmonyPatch(typeof(BotBossSpawn), nameof(BotBossSpawn.TrySpawn))]
internal static class PmcSpawnSpreadPatch
{
    private static readonly System.Random Rng = new();
    private static bool _warned;

    private static void Prefix(BotBossSpawn __instance, BossLocationSpawn wave, BotCreationData creationData)
    {
        if (!SpawnSpread.SpreadPmc.Value || wave == null || creationData == null || !wave.BossType.IsPmcBot()) return;
        try
        {
            SpawnSpread.NewRaidCheck();
            if (__instance._spawnSystem is not SpawnSystem system || system._spawnPoints == null) return;
            BotZone[] zones = __instance._allZones;
            if (zones == null || zones.Length == 0) return;
            var leave = __instance._spawner?.BotGame?.BotsController?.ZonesLeaveController;
            bool Blocked(BotZone z) => leave != null && leave.IsZoneBlockFor(z, wave.BossType);

            bool usePlayer = SpawnSpread.UsePlayerPoints.Value;
            var alive = SpawnSpread.AlivePlayers();
            var humans = alive.Where(p => !p.IsAI).Select(p => p.Position).ToList();
            var bots = alive.Where(p => p.IsAI).Select(p => p.Position).ToList();
            float now = Time.time;
            SpawnSpread.RecentGroups.RemoveAll(g => now - g.Time > 600f);
            var groups = SpawnSpread.RecentGroups.Select(g => g.Pos).ToList();

            var candidates = new List<(ISpawnPoint Point, float Human, float Group, float Bot)>();
            int offMesh = 0;
            foreach (ISpawnPoint sp in system._spawnPoints)
            {
                if (sp == null || sp.IsSnipeZone || sp.SpawnBlocked || !IsPmcStart(sp, usePlayer)) continue;
                if (!SpawnSpread.OnNavMesh(sp)) { offMesh++; continue; }
                candidates.Add((sp, SpawnSpread.MinDistance(sp.Position, humans), SpawnSpread.MinDistance(sp.Position, groups), SpawnSpread.MinDistance(sp.Position, bots)));
            }

            float minP = SpawnSpread.MinPlayerDistance.Value, minG = SpawnSpread.MinGroupDistance.Value;
            (float P, float G, float B)[] tiers = { (minP, minG, 20f), (minP * 0.66f, minG * 0.5f, 12f), (50f, 0f, 6f) };
            foreach (var (tp, tg, tb) in tiers)
            {
                var ok = candidates.Where(c => c.Human >= tp && c.Group >= tg && c.Bot >= tb).ToList();
                while (ok.Count > 0)
                {
                    // Prefer points farther from the players, without always taking the single farthest corner.
                    double total = ok.Sum(c => Math.Min(c.Human, 400f));
                    double roll = Rng.NextDouble() * total;
                    var pick = ok[ok.Count - 1];
                    foreach (var c in ok) { roll -= Math.Min(c.Human, 400f); if (roll <= 0) { pick = c; break; } }

                    BotZone zone = zones.FirstOrDefault(z => z != null && z.NameZone == pick.Point.BotZoneName && !Blocked(z))
                        ?? zones.Where(z => z != null && !Blocked(z)).OrderBy(z => (z.CenterOfSpawnPoints - pick.Point.Position).sqrMagnitude).FirstOrDefault();
                    if (zone == null) { ok.Remove(pick); continue; }

                    wave.BornZone = zone.NameZone;
                    wave._possibleShuffledZones.Clear();
                    SpawnSpread.Pending[creationData] = (pick.Point, zone);
                    SpawnSpread.Log($"{wave.BossType} group of {wave.EscortCount + 1} -> point {pick.Point.Name} (zone {zone.NameZone}), " +
                        $"nearest player {Fmt(pick.Human)}, nearest group {Fmt(pick.Group)}, nearest bot {Fmt(pick.Bot)} " +
                        $"[{ok.Count} of {candidates.Count} points qualified" + (offMesh > 0 ? $", {offMesh} skipped: not on walkable ground]" : "]"));
                    return;
                }
            }
            SpawnSpread.Log($"{wave.BossType} group: no free point away from players, leaving it to the game");
        }
        catch (Exception e)
        {
            if (!_warned) { _warned = true; TweakboxClientPlugin.Log.LogWarning("Spawns: PMC spread failed, using the game's own choice. " + e); }
        }
    }

    private static void Postfix(BossLocationSpawn wave, BotCreationData creationData, bool __result)
    {
        if (creationData == null || !SpawnSpread.Pending.TryGetValue(creationData, out var chosen)) return;
        SpawnSpread.Pending.Remove(creationData);
        if (__result)
        {
            SpawnSpread.RecentGroups.Add((chosen.Point.Position, Time.time));
            SpawnSpread.GroupPoints[chosen.Point.Id] = Time.time;
        }
        else SpawnSpread.Log($"{wave?.BossType} group: the game refused point {chosen.Point.Name} (zone {chosen.Zone.NameZone}), it will retry");
    }

    private static string Fmt(float d) => d == float.MaxValue ? "-" : $"{d:0}m";

    // Where a PMC group may start: the map's bot PMC points, and the entry points human PMCs spawn on (Player category with an
    // infiltration name, outside every bot zone). Player-category points INSIDE zones are player-scav spots in buildings and
    // raider / boss areas (Reserve's bunker has 11), not places a PMC enters the map from.
    private static bool IsPmcStart(ISpawnPoint sp, bool usePlayer)
    {
        if ((sp.Categories & ESpawnCategoryMask.BotPmc) != 0) return true;
        return usePlayer && (sp.Categories & ESpawnCategoryMask.Player) != 0 && !string.IsNullOrEmpty(sp.Infiltration)
            && string.IsNullOrEmpty(sp.BotZoneName);
    }
}

[HarmonyPatch(typeof(SpawnSystem), nameof(SpawnSystem.SelectAISpawnPoints),
    new[] { typeof(BotCreationData), typeof(BotZone), typeof(int), typeof(float), typeof(Vector3?), typeof(ActionIfNotEnoughPoints) })]
internal static class PmcSpawnPointHandoverPatch
{
    private static bool Prefix(BotCreationData profileData, BotZone zone, int maxCount, Vector3? closestBossPos, ref List<ISpawnPoint> __result)
    {
        if (profileData != null && SpawnSpread.Pending.TryGetValue(profileData, out var chosen) && zone == chosen.Zone && maxCount > 0)
        {
            __result = Enumerable.Repeat(chosen.Point, maxCount).ToList();
            return false;
        }
        return true;
    }

    // Remember which Boss point a boss-type group (not a support escort) took, and log every such group (rogues, raiders,
    // bosses) so their spawns can be checked afterwards - e.g. whether the Lighthouse Chalet rogues spread over its points.
    private static void Postfix(BotCreationData profileData, BotZone zone, Vector3? closestBossPos, List<ISpawnPoint> __result)
    {
        if (closestBossPos.HasValue || __result == null || __result.Count == 0 || profileData == null) return;
        try
        {
            if (!profileData.IsBossOrFollowerByTime()) return;
            WildSpawnType role = profileData.Profiles[0].Info.Settings.Role;
            if (role.IsPmcBot()) return;                                   // PMC groups are logged by the PMC patch
            SpawnSpread.NewRaidCheck();
            if (SpawnSpread.SpreadBosses.Value) SpawnSpread.UsedBossPoints[__result[0].Id] = Time.time;
            ISpawnPoint sp = __result[0];
            SpawnSpread.Log($"{role} group of {__result.Count} -> point {sp.Name} (zone {zone?.NameZone}) at ({sp.Position.x:0}, {sp.Position.z:0})");
        }
        catch { }
    }
}

// At raid start, write where each human player spawned and whether that spot is on walkable ground, so a spawn outside the
// map (Interchange rework) can be traced to its spawn point and blocked.
[HarmonyPatch(typeof(GameWorld), nameof(GameWorld.OnGameStarted))]
internal static class PlayerSpawnReportPatch
{
    private static void Postfix(GameWorld __instance)
    {
        if (!SpawnSpread.LogSpawns.Value) return;
        try
        {
            var humans = SpawnSpread.AlivePlayers().Where(p => !p.IsAI).ToList();
            SpawnSpread.RaidHeader(__instance.LocationId, humans.Select(p => p.Profile?.Nickname ?? "?"));
            foreach (Player p in humans)
            {
#if TWEAKBOX_DEBUG
                BotOverlay.AddMarker(p.Position, $"{p.Profile?.Nickname} spawn", BotOverlay.HumanColor);
#endif
                float d = SpawnSpread.NavDistance(p.Position);
                SpawnSpread.Log($"player {p.Profile?.Nickname} spawned at ({p.Position.x:0.0}, {p.Position.y:0.0}, {p.Position.z:0.0}) on " +
                    $"{__instance.LocationId}, walkable ground {(d == float.MaxValue ? "NOT FOUND within 4 m - outside the map?" : $"{d:0.0} m away")}");
            }
        }
        catch (Exception e) { TweakboxClientPlugin.Log.LogWarning("Spawns: player spawn report failed. " + e.Message); }
    }
}

// Every bot is tied to a core point of the map's patrol graph when it is created (BotOwner.StartCorePoint, looked up from the
// spawn point's CorePointId), and the game's own pathfinder needs it for every walk order. Player entry points carry
// CorePointId 0, which matches no core point, so a PMC group started on one (Use Player Spawn Points) had none: the first
// time something sent it walking through the game's pathfinder - ORBIT does that when it wakes a sleeping bot - the game
// threw, the wake stopped halfway and the bot stood frozen for the rest of the raid (Woods 2026-11-30: 10 of 12 PMCs).
// Such a bot now gets the nearest core point it can walk to and back from. Applies to any bot without one, whatever placed it.
[HarmonyPatch(typeof(BotOwner), nameof(BotOwner.Create))]
internal static class BotCorePointPatch
{
    private static void Prefix(Player player, BotsController botsController, ref AICorePoint corePointId)
    {
        if (player == null) return;
#if TWEAKBOX_DEBUG
        BotOverlay.BotSpawned(player);
#endif
        if (corePointId != null) return;
        try
        {
            Vector3 pos = player.Position;
            AICorePoint best = SpawnSpread.NearestCorePoint(botsController?.CoversData?.AICorePointsHolder?.CorePoints, pos, out bool reachable);
            if (best == null) return;
            corePointId = best;
            SpawnSpread.Log($"{player.Profile?.Info?.Settings?.Role} {player.Profile?.Nickname} spawned on a point without a core point at " +
                $"({pos.x:0}, {pos.z:0}): gave it core point {best.Id}, {Vector3.Distance(pos, best.Position):0} m away" +
                (reachable ? "" : " (no walkable path to any nearby core point - nearest used)"));
        }
        catch (Exception e) { TweakboxClientPlugin.Log.LogWarning("Spawns: core point fix failed. " + e.Message); }
    }
}

// PMC followers. The game spawns a PMC group's leader first and its followers a few seconds later (once the leader is
// active), on copies of the leader's point - but only if SpawnSystem.IsValidSpawn passes for that point (its only caller is
// BotSpawner.TryToSpawnInZoneInner, for "spawn on these given points"). AI PMCs are created on the Savage side, and the human
// entry points this mod also uses allow only side "Pmc", so the check failed; the followers fell back to the zone's own bot
// PMC points - which most zones don't have (Interchange rework: almost none) - and waited forever. Every group spawned as a
// lone leader (Woods 2026-11-30: 12 PMCs from 11 groups; Interchange 12-01: 12 instead of ~20). Followers of a group this
// mod placed may now join their leader on its point, unless a human player is within 30 m of it.
[HarmonyPatch(typeof(SpawnSystem), nameof(SpawnSystem.IsValidSpawn))]
internal static class PmcFollowerPointPatch
{
    private static void Postfix(ISpawnPoint spawnPoint, BotCreationData profileData, ref bool __result)
    {
        if (__result || spawnPoint == null || profileData == null) return;
        try
        {
            if (!SpawnSpread.GroupPoints.TryGetValue(spawnPoint.Id, out float placed) || Time.time - placed > 300f) return;
            if (!profileData._profileData.TryGetRole(out WildSpawnType role, out BotDifficulty _) || !role.IsPmcBot()) return;
            float human = SpawnSpread.MinDistance(spawnPoint.Position, SpawnSpread.AlivePlayers().Where(p => !p.IsAI).Select(p => p.Position));
            bool first = SpawnSpread.LoggedFollowers.Add(profileData);
            if (human < 30f)
            {
                if (first) SpawnSpread.Log($"{role} followers ({profileData.Count}) kept off point {spawnPoint.Name}: a player is {human:0} m away");
                return;
            }
            __result = true;
            if (first) SpawnSpread.Log($"{role} followers ({profileData.Count}) join their leader on point {spawnPoint.Name}");
        }
        catch { }
    }
}

// Log lines for the follower step, so a group that still spawns short can be traced: the moment the game sends a PMC leader's
// followers, and any PMC follower batch the game puts on hold.
[HarmonyPatch(typeof(BotBossSpawn), nameof(BotBossSpawn.SpawnBossSupports))]
internal static class PmcFollowerSendLogPatch
{
    private static void Prefix(BossLocationSpawn wave, List<ISpawnPoint> pointsToSpawn, bool forceSpawn)
    {
        try
        {
            if (wave == null || !wave.BossType.IsPmcBot() || wave.EscortCount <= 0) return;
            SpawnSpread.Log($"{wave.BossType} leader is up, sending {wave.EscortCount} followers" +
                (pointsToSpawn != null && pointsToSpawn.Count > 0 ? $" to point {pointsToSpawn[0].Name}" : " (no point given)") + (forceSpawn ? " [raid-start wave]" : ""));
        }
        catch { }
    }
}

[HarmonyPatch(typeof(BotSpawner), nameof(BotSpawner.TryToSpawnInZoneInner))]
internal static class PmcFollowerDelayLogPatch
{
    private static void Postfix(BotZone botZone, BotCreationData data, SimpleBotSpawnDelayModel __result)
    {
        if (__result == null || __result.Count <= 0 || data == null) return;
        try
        {
            if (!data._profileData.TryGetRole(out WildSpawnType role, out BotDifficulty _) || !role.IsPmcBot()) return;
            if (SpawnSpread.LoggedFollowers.Add(data))
                SpawnSpread.Log($"{role} group of {__result.Count} put on hold in zone {botZone?.NameZone} (no usable spawn point there yet)");
        }
        catch { }
    }
}

[HarmonyPatch(typeof(SpawnSystem), nameof(SpawnSystem.GetBossOrFollowerSpawnPoints))]
internal static class BossSpawnSpreadPatch
{
    private static bool Prefix(SpawnSystem.SpawnPointsFilteredCollection filteredPoints, int maxCount, BotZone zone, IBotZoneCollection zones, Vector3? closestBossPos)
    {
        if (!SpawnSpread.SpreadBosses.Value || closestBossPos.HasValue || zone == null || zones == null) return true;
        try
        {
            SpawnSpread.NewRaidCheck();
            var points = zone.SpawnPoints.Where(sp => sp != null && (sp.Categories & ESpawnCategoryMask.Boss) != 0).ToList();
            if (points.Count < 2) return true;
            Vector3? bossPos = zones.GetBossPosition(zone, null);
            if (bossPos.HasValue) points = points.OrderBy(sp => (sp.Position - bossPos.Value).sqrMagnitude).ToList();
            float now = Time.time, cd = SpawnSpread.ReuseCooldown.Value;
            bool Taken(ISpawnPoint sp) => SpawnSpread.UsedBossPoints.TryGetValue(sp.Id, out float t) && now - t < cd;
            if (!Taken(points[0])) return true;                       // the game's own pick is free: nothing to change
            var free = points.Where(sp => !Taken(sp)).ToList();
            if (free.Count == 0) return true;
            filteredPoints.InsertRange(free);
            filteredPoints.ClampPointsCountToMaximum(maxCount);
            filteredPoints.MultiplicatePointOnIndex(0, maxCount);
            SpawnSpread.Log($"boss-type group in {zone.NameZone}: point {points[0].Name} was taken, using {free[0].Name} " +
                $"({points.Count - free.Count} of {points.Count} boss points taken)");
            return false;
        }
        catch (Exception e)
        {
            TweakboxClientPlugin.Log.LogWarning("Spawns: boss spread failed, using the game's own choice. " + e.Message);
            return true;
        }
    }
}
