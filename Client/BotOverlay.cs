#if TWEAKBOX_DEBUG
// Testing build only (dotnet build -c Testing). Never in the release package.
//
// A see-through overlay for test raids: a label over every player and bot at any distance, through walls - role, name,
// distance, and what the bot is doing (asleep in ORBIT's ghost mode, the game's bot state when it isn't active, a missing
// core point, ORBIT's current objective, how long it has stood still) - plus a marker where every bot and player spawned
// this raid. Toggle with Insert (key and options in F12 > "Debug (testing build only)"). Only the PC that spawns the bots
// (the host) has their AI, so sleep / state / objective show there; other PCs see names and positions only.
using System;
using System.Collections.Generic;
using System.Reflection;
using BepInEx.Configuration;
using Comfort.Common;
using EFT;
using HarmonyLib;
using UnityEngine;

namespace TweakboxClient;

internal class BotOverlay : MonoBehaviour
{
    private const string Section = "Debug (testing build only)";
    internal static ConfigEntry<KeyboardShortcut> Key;
    internal static ConfigEntry<bool> Shown;
    internal static ConfigEntry<bool> ShowSpawns;
    internal static ConfigEntry<float> MarkerMinutes;
    internal static ConfigEntry<float> MaxDistance;

    internal static readonly Color HumanColor = new(0.45f, 1f, 0.45f);
    private static readonly Color PmcColor = new(1f, 0.45f, 0.35f);
    private static readonly Color ScavColor = new(1f, 0.88f, 0.3f);
    private static readonly Color RogueColor = new(0.75f, 0.55f, 1f);
    private static readonly Color BossColor = new(1f, 0.4f, 0.9f);
    private static readonly Color OtherColor = new(0.6f, 0.9f, 1f);

    internal static void Bind(ConfigFile config)
    {
        Key = config.Bind(Section, "Bot overlay key", new KeyboardShortcut(KeyCode.Insert), new ConfigDescription(
            "Shows / hides the bot overlay: a label over every bot and player through walls, and markers where they spawned.", null,
            new ConfigurationManagerAttributes { Order = -1 }));
        Shown = config.Bind(Section, "Bot overlay on", false, new ConfigDescription(
            "Same as pressing the overlay key.", null, new ConfigurationManagerAttributes { Order = -2 }));
        ShowSpawns = config.Bind(Section, "Bot overlay: spawn markers", true, new ConfigDescription(
            "Also mark where bots and players spawned this raid.", null, new ConfigurationManagerAttributes { Order = -3 }));
        MarkerMinutes = config.Bind(Section, "Bot overlay: keep spawn markers (min)", 15f, new ConfigDescription(
            "How long a spawn marker stays on screen.", new AcceptableValueRange<float>(1f, 120f),
            new ConfigurationManagerAttributes { Order = -4 }));
        MaxDistance = config.Bind(Section, "Bot overlay: max distance (m)", 2000f, new ConfigDescription(
            "Labels farther away than this are hidden.", new AcceptableValueRange<float>(50f, 3000f),
            new ConfigurationManagerAttributes { Order = -5 }));
    }

    // ---- spawn markers ----
    private sealed class Marker { public Vector3 Pos; public string Label; public Color Color; public float Time; public int Count; public string Clock; }
    private static readonly List<Marker> Markers = new();
    private static int _markerRaid;

    internal static void AddMarker(Vector3 pos, string label, Color color)
    {
        int raid = Singleton<GameWorld>.Instance != null ? Singleton<GameWorld>.Instance.GetHashCode() : 0;
        if (raid != _markerRaid) { _markerRaid = raid; Markers.Clear(); }
        float now = Time.time;
        foreach (Marker m in Markers)                                   // a group appearing on one spot = one marker "x4"
            if (m.Label == label && now - m.Time < 15f && (m.Pos - pos).sqrMagnitude < 25f) { m.Count++; return; }
        Markers.Add(new Marker { Pos = pos, Label = label, Color = color, Time = now, Count = 1, Clock = SpawnSpread.RaidClock() });
    }

    internal static void BotSpawned(Player player)
    {
        try
        {
            Classify(player, out string kind, out Color color);
            AddMarker(player.Position, kind + " spawn", color);
        }
        catch { }
    }

    private static void Classify(Player p, out string kind, out Color color)
    {
        if (!p.IsAI) { kind = "Player"; color = HumanColor; return; }
        WildSpawnType role = p.Profile?.Info?.Settings?.Role ?? WildSpawnType.assault;
        string r = role.ToString();
        if (role.IsPmcBot()) { kind = r.EndsWith("BEAR", StringComparison.OrdinalIgnoreCase) ? "PMC BEAR" : "PMC USEC"; color = PmcColor; }
        else if (role == WildSpawnType.assault || role == WildSpawnType.assaultGroup || role == WildSpawnType.cursedAssault) { kind = "Scav"; color = ScavColor; }
        else if (role == WildSpawnType.marksman) { kind = "Sniper scav"; color = ScavColor; }
        else if (role == WildSpawnType.exUsec) { kind = "Rogue"; color = RogueColor; }
        else if (role == WildSpawnType.pmcBot) { kind = "Raider"; color = RogueColor; }
        else if (r.StartsWith("boss", StringComparison.OrdinalIgnoreCase)) { kind = "Boss " + r.Substring(4); color = BossColor; }
        else if (r.StartsWith("follower", StringComparison.OrdinalIgnoreCase)) { kind = "Guard " + r.Substring(8); color = BossColor; }
        else if (r.StartsWith("sectant", StringComparison.OrdinalIgnoreCase)) { kind = "Cultist"; color = BossColor; }
        else { kind = r; color = OtherColor; }
    }

    // ---- ORBIT's public read-only API (Orbit.Api.OrbitTelemetry), looked up by name so this works without ORBIT ----
    private static bool _orbitLooked;
    private static Func<string, bool> _isDormant;
    private static MethodInfo _getObjective;
    private static FieldInfo _objCategory, _objStatus;

    private static void LookUpOrbit()
    {
        if (_orbitLooked) return;
        _orbitLooked = true;
        try
        {
            Type t = AccessTools.TypeByName("Orbit.Api.OrbitTelemetry");
            if (t == null) return;
            MethodInfo dormant = AccessTools.Method(t, "IsBotDormant", new[] { typeof(string) });
            if (dormant != null) _isDormant = (Func<string, bool>)Delegate.CreateDelegate(typeof(Func<string, bool>), dormant);
            _getObjective = AccessTools.Method(t, "GetBotObjective", new[] { typeof(string) });
            Type o = AccessTools.TypeByName("Orbit.Api.OrbitBotObjective");
            if (o != null) { _objCategory = AccessTools.Field(o, "Category"); _objStatus = AccessTools.Field(o, "Status"); }
        }
        catch (Exception e) { TweakboxClientPlugin.Log.LogWarning("Bot overlay: ORBIT lookup failed. " + e.Message); }
    }

    // ---- per-frame ----
    private struct Row { public Player P; public string Text; public Color Color; public bool Dim; public float Dist; }
    private readonly List<Row> _rows = new();
    private readonly Dictionary<string, (Vector3 Pos, float Since)> _moved = new();
    private string _summary = "";
    private float _nextRefresh;
    private GUIStyle _style;

    private void Update()
    {
        if (Key.Value.IsDown())
        {
            Shown.Value = !Shown.Value;
            TweakboxClientPlugin.Log.LogInfo($"Bot overlay {(Shown.Value ? "on" : "off")} (camera: {FindCamera()?.name ?? "none found"})");
        }
        if (!Shown.Value || Time.time < _nextRefresh) return;
        _nextRefresh = Time.time + 0.25f;
        try { Refresh(); } catch (Exception e) { _rows.Clear(); _summary = "Bot overlay error: " + e.Message; }
    }

    private void Refresh()
    {
        _rows.Clear();
        GameWorld world = Singleton<GameWorld>.Instance;
        Player me = world?.MainPlayer;
        if (world == null || me == null || world.AllAlivePlayersList == null) { _summary = $"Bot overlay [{Key.Value}]: not in a raid"; return; }
        LookUpOrbit();
        float now = Time.time;
        int bots = 0, asleep = 0, notActive = 0, standing = 0, noCore = 0;
        bool haveAi = false;
        var lines = new List<string>(4);
        foreach (Player p in world.AllAlivePlayersList)
        {
            if (p == null || p == me || p.HealthController == null || !p.HealthController.IsAlive) continue;
            Vector3 pos = p.Position;
            float dist = Vector3.Distance(me.Position, pos);
            Classify(p, out string kind, out Color color);
            lines.Clear();
            lines.Add($"{kind} {p.Profile?.Nickname} {dist:0} m");
            bool dim = false;
            if (p.IsAI)
            {
                bots++;
                string id = p.ProfileId;
                if (!_moved.TryGetValue(id, out var mv) || (mv.Pos - pos).sqrMagnitude > 1f) _moved[id] = mv = (pos, now);
                float still = now - mv.Since;
                BotOwner bot = p.AIData?.BotOwner;
                bool sleeping = _isDormant != null && _isDormant(id);
                var state = new List<string>(3);
                if (sleeping) { asleep++; dim = true; state.Add("ASLEEP"); }
                if (bot != null)
                {
                    haveAi = true;
                    string bs = bot.BotState.ToString();
                    if (!sleeping && bs != "Active") { notActive++; state.Add("NOT ACTIVE: " + bs); }
                    if (bot.StartCorePoint == null) { noCore++; state.Add("NO CORE POINT"); }
                }
                if (still >= 20f) { standing++; state.Add($"still {still:0}s"); }
                if (state.Count > 0) lines.Add(string.Join(" | ", state));
                string objective = Objective(id);
                if (objective != null) lines.Add(objective);
            }
            _rows.Add(new Row { P = p, Text = string.Join("\n", lines), Color = color, Dim = dim, Dist = dist });
        }
        _summary = $"Bot overlay [{Key.Value}]  {bots} bots: {bots - asleep} awake, {asleep} asleep (ghost), {notActive} awake but not active, " +
                   $"{standing} standing still 20s+" + (noCore > 0 ? $", {noCore} WITHOUT CORE POINT" : "") +
                   (haveAi || bots == 0 ? "" : "  (no bot AI on this PC - only the host sees bot states)");
    }

    private static string Objective(string profileId)
    {
        if (_getObjective == null) return null;
        try
        {
            object o = _getObjective.Invoke(null, new object[] { profileId });
            if (o == null) return null;
            string cat = _objCategory?.GetValue(o) as string, status = _objStatus?.GetValue(o) as string;
            return string.IsNullOrEmpty(cat) ? null : $"ORBIT: {cat} ({status})";
        }
        catch { return null; }
    }

    // Camera.main if EFT has one tagged, else the highest enabled camera drawing to the screen (scope cameras render to a
    // texture and are skipped). Re-checked every second; the choice is logged when it changes.
    private Camera _cam;
    private float _camCheck;
    private Camera FindCamera()
    {
        if (_cam != null && _cam.isActiveAndEnabled && Time.unscaledTime < _camCheck) return _cam;
        _camCheck = Time.unscaledTime + 1f;
        Camera best = Camera.main;
        if (best == null || !best.isActiveAndEnabled)
        {
            best = null;
            foreach (Camera c in Camera.allCameras)
                if (c != null && c.isActiveAndEnabled && c.targetTexture == null && (best == null || c.depth > best.depth)) best = c;
        }
        if (best != _cam) TweakboxClientPlugin.Log.LogInfo($"Bot overlay: drawing with camera '{best?.name ?? "none"}'" + (best == Camera.main ? " (Camera.main)" : ""));
        _cam = best;
        return _cam;
    }

    private void OnGUI()
    {
        if (!Shown.Value) return;
        _style ??= new GUIStyle(GUI.skin.label) { alignment = TextAnchor.LowerCenter, wordWrap = false };
        Camera cam = FindCamera();
        if (cam == null)
        {
            _style.alignment = TextAnchor.UpperLeft;
            _style.fontSize = 14;
            Shadowed(new Rect(12f, 34f, Screen.width - 24f, 24f), $"Bot overlay [{Key.Value}]: no camera found", Color.white);
            _style.alignment = TextAnchor.LowerCenter;
            return;
        }

        if (ShowSpawns.Value)
        {
            float keep = MarkerMinutes.Value * 60f, now = Time.time;
            Vector3 me = Singleton<GameWorld>.Instance?.MainPlayer?.Position ?? cam.transform.position;
            foreach (Marker m in Markers)
            {
                if (now - m.Time > keep) continue;
                float d = Vector3.Distance(me, m.Pos);
                if (d > MaxDistance.Value) continue;
                string count = m.Count > 1 ? $" x{m.Count}" : "";
                Draw(cam, m.Pos + Vector3.up * 0.3f, $"+ {m.Label}{count} at {m.Clock}  ({d:0} m)", m.Color * new Color(1f, 1f, 1f, 0.7f), 11);
            }
        }
        foreach (Row r in _rows)
        {
            if (r.P == null || r.Dist > MaxDistance.Value) continue;
            Color c = r.Dim ? r.Color * new Color(0.65f, 0.65f, 0.65f, 0.8f) : r.Color;
            Draw(cam, r.P.Position + Vector3.up * 2.0f, r.Text, c, r.Dist < 150f ? 14 : 12);
        }
        _style.alignment = TextAnchor.UpperLeft;
        _style.fontSize = 14;
        Shadowed(new Rect(12f, 34f, Screen.width - 24f, 24f), _summary, Color.white);
        _style.alignment = TextAnchor.LowerCenter;
    }

    // WorldToViewportPoint, not WorldToScreenPoint: with DLSS / FSR the camera renders at a lower resolution than the screen.
    private void Draw(Camera cam, Vector3 world, string text, Color color, int size)
    {
        Vector3 v = cam.WorldToViewportPoint(world);
        if (v.z <= 0f) return;
        _style.fontSize = size;
        Vector2 s = _style.CalcSize(new GUIContent(text));
        float x = v.x * Screen.width, y = (1f - v.y) * Screen.height;
        Shadowed(new Rect(x - s.x / 2f, y - s.y, s.x, s.y), text, color);
    }

    private void Shadowed(Rect rect, string text, Color color)
    {
        _style.normal.textColor = new Color(0f, 0f, 0f, color.a);
        GUI.Label(new Rect(rect.x + 1f, rect.y + 1f, rect.width, rect.height), text, _style);
        _style.normal.textColor = color;
        GUI.Label(rect, text, _style);
    }
}
#endif
