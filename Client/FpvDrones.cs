using System;
using System.Collections.Generic;
using System.Linq;
using BepInEx.Configuration;
using Comfort.Common;
using EFT;
using EFT.Ballistics;
using EFT.Communications;
using EFT.InventoryLogic;
using HarmonyLib;
using Systems.Effects;
using UnityEngine;
using Random = UnityEngine.Random;

namespace TweakboxClient;

// FPV drone strikes. In co-op (Fika) the host runs them for everyone - see FpvNet for who does what.
// On the outdoor maps 0-2 strikes per raid, never in the first minutes: a small kamikaze drone flies in from a few hundred
// metres, weaving like a pilot flies it, buzzing, then dives at a player who is outdoors. It goes off like an RGN impact
// grenade where it hits - if you went inside, it hits the roof (the fragments are real projectiles, so the roof stops them).
// One hit brings it down: it falls and goes off where it lands. Carrying the signal detector ("The Eye") warns you.
internal static class FpvDrones
{
    internal const string Section = "FPV Drones";
    internal const string WarheadTemplate = "617fd91e5539a84ec44ce155";    // RGN impact grenade (user: same numbers for a first test)
    internal const string DetectorTemplate = "6655e35b6bc645cb7b059912";   // "The Eye" mortar strike signaling device
    internal static readonly HashSet<string> Maps = new(StringComparer.OrdinalIgnoreCase)
    {
        "bigmap", "woods", "shoreline", "lighthouse", "rezervbase", "tarkovstreets",
    };

    internal static ConfigEntry<bool> Enabled;
    internal static ConfigEntry<int> MaxPerRaid;
    internal static ConfigEntry<float> EarliestMinute;
    internal static ConfigEntry<float> BuzzVolume;

    internal static void Bind(ConfigFile config)
    {
        Enabled = config.Bind(Section, "Drone Strikes", true,
            "FPV drones with a warhead may come for you on the outdoor maps (Customs, Woods, Shoreline, Lighthouse, Reserve, Streets).");
        MaxPerRaid = config.Bind(Section, "Most Drones Per Raid", 2,
            new ConfigDescription("Each raid gets between 0 and this many drone strikes, at random.", new AcceptableValueRange<int>(0, 5)));
        EarliestMinute = config.Bind(Section, "Not Before Minute", 5f,
            new ConfigDescription("No drone comes in the first minutes of a raid.", new AcceptableValueRange<float>(0f, 30f)));
        BuzzVolume = config.Bind(Section, "Buzz Volume", 1f,
            new ConfigDescription("How loud the incoming drone's motors are.", new AcceptableValueRange<float>(0f, 1.5f)));
    }

    // A random player for a strike: a human (never a bot), alive, outdoors under open sky - in co-op any of the group.
    internal static Player PickTarget(GameWorld world)
    {
        List<Player> candidates = world.AllAlivePlayersList
            .Where(p => p != null && !p.IsAI && p.HealthController.IsAlive && UnderOpenSky(p)).ToList();
        return candidates.Count == 0 ? null : candidates[Random.Range(0, candidates.Count)];
    }

    // Outdoors and under open sky (not under a roof, a bridge or in a bunker).
    internal static bool UnderOpenSky(Player player)
    {
        return player.Environment == EnvironmentType.Outdoor
            && !Physics.Raycast(player.Position + Vector3.up * 1.9f, Vector3.up, 80f, LayersMaskController.GrenadeObstaclesColliderMask);
    }

    internal static bool HasDetector(Player player)
    {
        try
        {
            return player.Inventory.Equipment.GetAllItems().Any(i => i.TemplateId == DetectorTemplate);
        }
        catch
        {
            return false;
        }
    }
}

// The real model (tools/fpv/build_fpv.py): loaded once through the game's own asset system, so a co-op client downloads the
// bundle from the server like any other mod bundle. Until it is there the drone uses the placeholder.
internal static class FpvModel
{
    internal const string Key = "assets/content/items/mods/tweakbox_fpv/fpv_drone.bundle";
    // motor hubs in the drone's space (fpv_export_unity.py points.json) and spin seen from above: +1 clockwise
    internal static readonly (Vector3 Hub, float Spin)[] Motors =
    {
        (new Vector3(-0.1096f, 0.019f, 0.1096f), 1f), (new Vector3(0.1096f, 0.019f, 0.1096f), -1f),
        (new Vector3(-0.1096f, 0.019f, -0.1096f), -1f), (new Vector3(0.1096f, 0.019f, -0.1096f), 1f),
    };

    private static bool _loading, _failed;
    internal static GameObject Prefab { get; private set; }

    internal static async void Load()
    {
        if (Prefab != null || _loading || _failed || !Singleton<Diz.Resources.IEasyAssets>.Instantiated)
        {
            return;
        }

        _loading = true;
        try
        {
            Diz.Resources.IEasyAssets assets = Singleton<Diz.Resources.IEasyAssets>.Instance;
            await EasyAssetsExtensions.LoadBundles(assets.Retain(new[] { Key }));
            Prefab = assets.GetAsset<GameObject>(Key);
            TweakboxClientPlugin.Log.LogInfo(Prefab != null ? "FPV drones: model loaded." : "FPV drones: model bundle loaded but no prefab in it.");
        }
        catch (Exception ex)
        {
            _failed = true;
            TweakboxClientPlugin.Log.LogError("FPV drones: model failed to load, using the placeholder: " + ex.Message);
        }
        finally
        {
            _loading = false;
        }
    }
}

// Plans the raid's strikes (host only) and runs them: at a strike's time a target is picked (outdoors, open sky); a target
// carrying the signal detector ("The Eye") is warned right then, and the drone launches WarningSeconds later wherever the
// target is by then - the warning is the time to find cover (inside, the drone hits the roof).
internal sealed class FpvDirector : MonoBehaviour
{
    internal const float WarningSeconds = 30f;
    internal static FpvDirector Instance;
    private static AudioClip _alarmClip;
    private GameWorld _world;
    private readonly List<float> _times = new();
    private readonly List<(float At, Player Target)> _launches = new();
    private readonly List<(float At, Player Target)> _pulses = new();

    private void Awake()
    {
        Instance = this;
    }

    private void Update()
    {
        if (!Singleton<GameWorld>.Instantiated)
        {
            _world = null;
            _times.Clear(); _launches.Clear(); _pulses.Clear();
            return;
        }

        GameWorld world = Singleton<GameWorld>.Instance;
        if (world != _world)
        {
            _world = world;                                     // a new raid is loading: planned when it starts (OnRaidStarted)
            _times.Clear(); _launches.Clear(); _pulses.Clear();
        }

        if (_times.Count > 0 && Time.time >= _times[0] && FpvDrones.Enabled.Value)
        {
            if (Commit(FpvDrones.PickTarget(world), false))
            {
                _times.RemoveAt(0);
            }
            else
            {
                _times[0] = Time.time + Random.Range(30f, 60f);   // target inside / under cover: try again a bit later
            }
        }

        for (int i = _launches.Count - 1; i >= 0; i--)
        {
            if (Time.time >= _launches[i].At)
            {
                Player target = _launches[i].Target;
                _launches.RemoveAt(i);
                if (target != null && target.HealthController.IsAlive)
                {
                    FpvDrone.Launch(target);
                }
            }
        }

        for (int i = _pulses.Count - 1; i >= 0; i--)
        {
            if (Time.time >= _pulses[i].At)
            {
                Player target = _pulses[i].Target;
                _pulses.RemoveAt(i);
                _alarmClip ??= Resources.Load<AudioClip>("Audio/item_mobile_phone_vibration_oneshot");
                if (_alarmClip != null && target != null)
                {
                    AudioSource.PlayClipAtPoint(_alarmClip, target.Position + Vector3.up, 0.6f);
                }
            }
        }
    }

    // From the raid's real start (FpvRaidStartPatch), not from when the map began loading: loading and waiting for the
    // other players can take minutes, which would eat into "Not Before Minute".
    internal void OnRaidStarted(GameWorld world)
    {
        _world = world;
        _launches.Clear(); _pulses.Clear();
        if (FpvDrones.Maps.Contains(world.LocationId ?? ""))
        {
            FpvModel.Load();                                    // co-op clients too: they show the host's drones
        }

        PlanRaid(world);
    }

    private void PlanRaid(GameWorld world)
    {
        _times.Clear();
        if (!FpvDrones.Maps.Contains(world.LocationId ?? "") || FpvNet.IsClient)
        {
            return;                                             // co-op clients: the host plans for everyone
        }

        int count = Random.Range(0, FpvDrones.MaxPerRaid.Value + 1);
        float first = FpvDrones.EarliestMinute.Value * 60f;
        for (int i = 0; i < count; i++)
        {
            _times.Add(Time.time + Random.Range(first, first + 30f * 60f));
        }

        _times.Sort();
        TweakboxClientPlugin.Log.LogInfo($"FPV drones: {world.LocationId}: {count} strike(s) planned"
            + (count > 0 ? " at minute " + string.Join(", ", _times.Select(t => ((t - Time.time) / 60f).ToString("0.0"))) : "") + ".");
    }

    // A strike on this target: early warning now (if they carry The Eye), the drone after `delay` seconds.
    // force = the debug buttons: also when the target is indoors (tests the roof hit).
    private bool Commit(Player target, bool force, float delay = WarningSeconds)
    {
        if (target == null || !target.HealthController.IsAlive || (!force && !FpvDrones.UnderOpenSky(target)))
        {
            return false;
        }

        if (delay > 0f)
        {
            if (target.IsYourPlayer)
            {
                WarnIfDetector(target);
            }
            else
            {
                FpvNet.Send(new FpvMessage { Kind = FpvNet.Warn, ProfileId = target.ProfileId });   // their own screen
            }
        }

        _launches.Add((Time.time + delay, target));
        TweakboxClientPlugin.Log.LogInfo($"FPV drones: strike on {target.Profile?.Nickname}, drone in {delay:0} s.");
        return true;
    }

    private void WarnIfDetector(Player player)
    {
        if (!FpvDrones.HasDetector(player))
        {
            return;
        }

        NotificationManager.DisplayWarningNotification("Signal detector: FPV drone launched towards you - about 30 seconds!", ENotificationDurationType.Long);
        for (int k = 0; k < 3; k++)
        {
            _pulses.Add((Time.time + k * 0.7f, player));
        }
    }

    // Co-op client: the host has sent a drone at someone - warn this player if it's them and they carry The Eye.
    internal void OnNetWarn(string profileId)
    {
        Player me = Singleton<GameWorld>.Instantiated ? Singleton<GameWorld>.Instance.MainPlayer : null;
        if (me != null && me.ProfileId == profileId && me.HealthController.IsAlive)
        {
            WarnIfDetector(me);
        }
    }

    // Testing build: a strike on a random player who is outdoors (anyone in the group), like a real one.
    internal void LaunchAtRandom()
    {
        FpvModel.Load();
        if (FpvNet.IsClient || !Singleton<GameWorld>.Instantiated || !Commit(FpvDrones.PickTarget(Singleton<GameWorld>.Instance), false))
        {
            TweakboxClientPlugin.Log.LogWarning("FPV drones: no drone sent (host only, in a raid, someone outdoors under open sky).");
        }
    }

    internal void LaunchNow(bool withWarning)
    {
        FpvModel.Load();
        if (FpvNet.IsClient)
        {
            TweakboxClientPlugin.Log.LogWarning("FPV drones: only the host can send test drones.");
            return;
        }

        if (!Singleton<GameWorld>.Instantiated || !Commit(Singleton<GameWorld>.Instance.MainPlayer, true, withWarning ? WarningSeconds : 0f))
        {
            TweakboxClientPlugin.Log.LogWarning("FPV drones: no drone sent (not in a raid, or dead).");
        }
    }
}

// One drone: flight, buzz, hit box, explosion.
internal sealed class FpvDrone : MonoBehaviour
{
    // (user, first test: "came so fast and so small that I had no chance to fire at it") - slower, lower, and it circles you
    // for a while like a pilot lining up before the dive, which is when you can see it against the sky and shoot it.
    // (test 2: circling at 70-100 m was too far to hit - Tarkov distances feel longer; shotguns need it close)
    private const float CruiseSpeed = 20f, LoiterSpeed = 12f, DiveSpeed = 30f;   // m/s (72 / 43 / 108 km/h)
    private const float CruiseHeight = 30f, LoiterHeight = 15f;                  // metres above the target
    private const float Radius = 0.18f;                                          // flight collision sphere
    private const float BuzzFadeIn = 5f;                                         // seconds
    private enum Phase { Approach, Loiter, Dive }
    private static AudioClip _buzzClip;
    internal static readonly Dictionary<int, FpvDrone> Live = new();   // by Id (co-op messages name drones by it)
    private static int _nextId;

    internal int Id;
    private bool _puppet, _reported;                        // puppet = a co-op client's copy that follows the host's drone
    private float _sendTimer, _netTime;
    private Vector3 _netPos, _netVel;
    private Quaternion _netRot = Quaternion.identity;
    private byte _netPhase;

    private Player _target;
    private Vector3 _velocity, _lastTarget;
    private float _age, _phase, _groundY, _groundCheck;
    private Phase _state;
    private float _loiterRadius, _loiterAngle, _loiterDir, _loiterEnd;
    private int _hitsToDown, _hits;
    private bool _falling, _done;
    private Collider _hitBox;
    private AudioSource _buzz;
    private Transform[] _props;
    private float[] _spin;
    private readonly RaycastHit[] _castHits = new RaycastHit[8];

    internal static void Launch(Player target)
    {
        Vector3 aim = target.Position + Vector3.up * 1.2f;
        float bearing = Random.Range(0f, 360f);
        Vector3 start = aim + Quaternion.Euler(0f, bearing, 0f) * Vector3.forward * Random.Range(250f, 350f) + Vector3.up * (CruiseHeight + 10f);
        var go = new GameObject("TweakboxFpvDrone");
        go.transform.position = start;
        var drone = go.AddComponent<FpvDrone>();
        drone.Id = ++_nextId;
        Live[drone.Id] = drone;
        drone._target = target;
        drone._lastTarget = aim;
        drone._velocity = (aim - start).normalized * CruiseSpeed;
        drone._hitsToDown = 1;                              // user 2026-12-04: one hit always brings it down
        drone._phase = Random.Range(0f, 10f);
        drone._groundY = start.y - CruiseHeight;
        drone._loiterRadius = Random.Range(35f, 55f);
        drone._loiterDir = Random.value < 0.5f ? -1f : 1f;
        TweakboxClientPlugin.Log.LogInfo($"FPV drones: drone launched {Vector3.Distance(start, aim):0} m out at {target.Profile?.Nickname}.");
    }

    private void Start()
    {
        if (FpvModel.Prefab == null || !BuildModel())
        {
            BuildPlaceholder();
        }

        AddHitBox();
        _buzz = gameObject.AddComponent<AudioSource>();
        _buzz.clip = _buzzClip ??= MakeBuzz();
        _buzz.loop = true;
        _buzz.spatialBlend = 1f;
        _buzz.dopplerLevel = 1f;
        _buzz.rolloffMode = AudioRolloffMode.Logarithmic;
        _buzz.minDistance = 8f;
        _buzz.maxDistance = 600f;
        _buzz.volume = 0f;                                  // fades in (Update)
        if (Singleton<BetterAudio>.Instantiated)
        {
            _buzz.outputAudioMixerGroup = Singleton<BetterAudio>.Instance.OutEnvironment ?? Singleton<BetterAudio>.Instance.VeryStandartMixerGroup;
        }

        _buzz.Play();
    }

    private void Update()
    {
        if (_done)
        {
            return;
        }

        float dt = Mathf.Min(Time.deltaTime, 0.05f);
        _age += dt;
        if (_puppet)
        {
            FollowHost(dt);
            return;
        }

        if (_age > 120f)
        {
            FpvNet.Send(new FpvMessage { Kind = FpvNet.Remove, Id = Id });
            Destroy(gameObject);                            // lost its target somewhere: fly off quietly
            return;
        }

        if (_target != null && _target.HealthController.IsAlive)
        {
            _lastTarget = _target.Position + Vector3.up * 1.2f;
        }

        Vector3 pos = transform.position;
        if (_falling)
        {
            _velocity += Physics.gravity * dt;
            transform.Rotate(new Vector3(260f, 90f, 170f) * dt, Space.Self);   // tumbling
        }
        else
        {
            Steer(pos, dt);
        }

        Vector3 next = pos + _velocity * dt;
        if (Hit(pos, next, out RaycastHit hit))
        {
            Explode(hit.point - _velocity.normalized * 0.05f, hit.normal);
            return;
        }

        if (!_falling && Vector3.Distance(next, _lastTarget) < 1.3f)
        {
            Explode(next, Vector3.up);
            return;
        }

        transform.position = next;
        if (!_falling && _velocity.sqrMagnitude > 1f)
        {
            // nose along the flight path, banked into turns
            Vector3 flat = Vector3.ProjectOnPlane(_velocity, Vector3.up);
            float bank = Mathf.Clamp(Vector3.SignedAngle(flat, Vector3.ProjectOnPlane(_lastTarget - next, Vector3.up), Vector3.up), -45f, 45f);
            transform.rotation = Quaternion.LookRotation(_velocity) * Quaternion.Euler(0f, 0f, -bank);
        }

        SpinAndBuzz(dt);
        SendState(dt);
    }

    private void SpinAndBuzz(float dt)
    {
        for (int i = 0; i < _props.Length; i++)
        {
            _props[i].Rotate(0f, _spin[i] * (_falling ? 300f : 2600f) * dt, 0f, Space.Self);
        }

        if (_buzz != null)
        {
            float wanted = _falling ? 0.6f : _state == Phase.Dive ? 1.3f : _state == Phase.Loiter ? 1.08f : 1f;
            _buzz.pitch = Mathf.MoveTowards(_buzz.pitch, wanted, dt * 0.6f);
            _buzz.volume = FpvDrones.BuzzVolume.Value * Mathf.SmoothStep(0f, 1f, _age / BuzzFadeIn);   // (user: fade in, don't just start)
        }
    }

    // Co-op host: where the drone is, 15 times a second.
    private void SendState(float dt)
    {
        _sendTimer -= dt;
        if (_sendTimer > 0f || !FpvNet.IsHost)
        {
            return;
        }

        _sendTimer = 1f / 15f;
        FpvNet.Send(new FpvMessage
        {
            Kind = FpvNet.State, Id = Id, Pos = transform.position, Vel = _velocity, Rot = transform.rotation,
            Phase = (byte)(_falling ? 3 : (int)_state),
        });
    }

    // Co-op client: follow the host's drone smoothly (a little ahead along its last known velocity to cover the lag).
    private void FollowHost(float dt)
    {
        if (Time.time - _netTime > 5f)
        {
            Destroy(gameObject);                            // the host went quiet
            return;
        }

        Vector3 predicted = _netPos + _netVel * Mathf.Min(Time.time - _netTime, 0.3f);
        float k = 1f - Mathf.Exp(-12f * dt);
        transform.position = (transform.position - predicted).sqrMagnitude > 400f ? predicted : Vector3.Lerp(transform.position, predicted, k);
        transform.rotation = Quaternion.Slerp(transform.rotation, _netRot, k);
        _falling = _netPhase == 3;
        _state = (Phase)Mathf.Min(_netPhase, (byte)2);
        SpinAndBuzz(dt);
    }

    internal static void OnNetState(FpvMessage m)
    {
        if (!Live.TryGetValue(m.Id, out FpvDrone drone) || drone == null)
        {
            FpvModel.Load();
            var go = new GameObject("TweakboxFpvDrone");
            go.transform.SetPositionAndRotation(m.Pos, m.Rot);
            drone = go.AddComponent<FpvDrone>();
            drone._puppet = true;
            drone.Id = m.Id;
            Live[m.Id] = drone;
            TweakboxClientPlugin.Log.LogInfo("FPV drones: the host's drone is on its way.");
        }

        drone._netPos = m.Pos;
        drone._netVel = m.Vel;
        drone._netRot = m.Rot;
        drone._netPhase = m.Phase;
        drone._netTime = Time.time;
    }

    internal static void OnNetExplode(FpvMessage m)
    {
        if (Live.TryGetValue(m.Id, out FpvDrone drone) && drone != null)
        {
            drone._done = true;
            Destroy(drone.gameObject);
        }

        ExplosionEffect(m.Pos, m.Vel, true);
    }

    internal static void OnNetRemove(int id)
    {
        if (Live.TryGetValue(id, out FpvDrone drone) && drone != null)
        {
            Destroy(drone.gameObject);
        }
    }

    // Co-op host: a teammate hit the drone on their screen.
    internal static void OnNetHit(int id)
    {
        if (Live.TryGetValue(id, out FpvDrone drone) && drone != null && !drone._puppet)
        {
            drone.ShotDown("by a teammate");
        }
    }

    private void OnDestroy()
    {
        if (Live.TryGetValue(Id, out FpvDrone drone) && drone == this)
        {
            Live.Remove(Id);
        }
    }

    // Approach (weaving, at height) -> loiter (circles the target at 35-55 m for 5-9 s, lining up) -> dive.
    private void Steer(Vector3 pos, float dt)
    {
        _groundCheck -= dt;
        if (_groundCheck <= 0f)
        {
            _groundCheck = 0.25f;
            if (Physics.Raycast(new Vector3(pos.x, pos.y + 300f, pos.z), Vector3.down, out RaycastHit ground, 700f, LayersMaskController.GrenadeObstaclesColliderMask))
            {
                _groundY = ground.point.y;
            }
        }

        Vector3 flatTo = Vector3.ProjectOnPlane(_lastTarget - pos, Vector3.up);
        float flat = flatTo.magnitude;
        float t = _age + _phase;
        if (_state == Phase.Approach && flat < _loiterRadius + 15f)
        {
            _state = Phase.Loiter;
            _loiterAngle = Mathf.Atan2(-flatTo.z, -flatTo.x);          // where we are on the circle round the target
            _loiterEnd = _age + Random.Range(5f, 9f);
        }
        else if (_state == Phase.Loiter && _age >= _loiterEnd)
        {
            _state = Phase.Dive;
        }

        Vector3 goal;
        float speed, turn, weave;
        switch (_state)
        {
            case Phase.Approach:
                goal = new Vector3(_lastTarget.x, Mathf.Max(_lastTarget.y + CruiseHeight, _groundY + 25f), _lastTarget.z);
                speed = CruiseSpeed; turn = 90f; weave = 8f;
                break;
            case Phase.Loiter:
                _loiterAngle += _loiterDir * LoiterSpeed / _loiterRadius * dt;
                float ahead = _loiterAngle + _loiterDir * 0.35f;          // aim a little ahead on the circle
                goal = _lastTarget + new Vector3(Mathf.Cos(ahead), 0f, Mathf.Sin(ahead)) * _loiterRadius;
                goal.y = Mathf.Max(_lastTarget.y + LoiterHeight + Mathf.Sin(t * 0.9f) * 3f, _groundY + 10f);
                speed = LoiterSpeed; turn = 120f; weave = 3f;
                break;
            default:
                goal = _lastTarget;
                speed = DiveSpeed; turn = 200f; weave = Mathf.Clamp01((flat - 25f) / 60f) * 4f;
                break;
        }

        Vector3 dir = (goal - pos).normalized;
        Vector3 side = Vector3.Cross(Vector3.up, dir).normalized;
        Vector3 desired = (goal - pos) + side * (Mathf.Sin(t * 1.3f) * weave + Mathf.Sin(t * 3.1f) * weave * 0.3f)
                          + Vector3.up * (Mathf.Sin(t * 1.9f) * weave * 0.35f);
        _velocity = Vector3.RotateTowards(_velocity, desired.normalized * speed, turn * Mathf.Deg2Rad * dt, 20f * dt);
    }

    private bool Hit(Vector3 from, Vector3 to, out RaycastHit best)
    {
        best = default;
        Vector3 d = to - from;
        float length = d.magnitude;
        if (length < 1e-4f)
        {
            return false;
        }

        int n = Physics.SphereCastNonAlloc(from, Radius, d / length, _castHits, length, LayersMaskController.GrenadeObstaclesColliderMask);
        bool found = false;
        for (int i = 0; i < n; i++)
        {
            if (_castHits[i].collider == _hitBox || (found && _castHits[i].distance >= best.distance))
            {
                continue;
            }

            if (_castHits[i].distance == 0f && _castHits[i].point == Vector3.zero)
            {
                _castHits[i].point = from;                  // started inside something
            }

            best = _castHits[i];
            found = true;
        }

        return found;
    }

    // Shot: one hit drops it. On a co-op client only this player's own shots count, and they are reported to the host, which
    // brings the drone down for everyone.
    private void OnShot(DamageInfo damage)
    {
        if (_falling || _done)
        {
            return;
        }

        if (_puppet)
        {
            if (!_reported && damage.Player?.iPlayer != null && damage.Player.iPlayer.IsYourPlayer)
            {
                _reported = true;
                FpvNet.Send(new FpvMessage { Kind = FpvNet.Hit, Id = Id });
                TweakboxClientPlugin.Log.LogInfo("FPV drones: hit the drone - told the host.");
            }

            return;
        }

        if (++_hits >= _hitsToDown)
        {
            ShotDown("shot");
        }
    }

    private void ShotDown(string how)
    {
        if (_falling || _done)
        {
            return;
        }

        _falling = true;
        _velocity = _velocity * 0.4f + Random.insideUnitSphere * 3f;
        TweakboxClientPlugin.Log.LogInfo($"FPV drones: drone shot down ({how}).");
    }

    // Host / single player: the explosion with its damage (co-op clients get the effect from OnNetExplode).
    private void Explode(Vector3 position, Vector3 normal)
    {
        _done = true;
        FpvNet.Send(new FpvMessage { Kind = FpvNet.Explode, Id = Id, Pos = position, Vel = normal });
        ExplosionEffect(position, normal, false);
        try
        {
            if (CreateWarhead() is ThrowWeap warhead)
            {
                // Grenade.Explosion, except for the damage type: with Fika an "artillery" blast is worked out here for every
                // player and handed to each one (the route Fika's own artillery uses); a grenade's blast would only reach
                // the host's own character. Fragments are bullets, so they reach everyone either way.
                Vector3 at = position + normal * 0.08f;
                EDamageType type = FpvNet.FikaLoaded ? EDamageType.Artillery : EDamageType.GrenadeFragment;
                if (Singleton<GlobalEventDispatcher>.Instantiated)
                {
                    Singleton<GlobalEventDispatcher>.Instance.GrenadeExplosion(position, null, false, 0f, 0f, -1);   // bots hear it
                }

                warhead.Explosion(at, null, Singleton<GameWorld>.Instance.SharedBallisticsCalculator, warhead, () =>
                {
                    DamageInfo info = Grenade.GetDamageInfo(warhead, null, at, false);
                    info.DamageType = type;
                    return info;
                }, 0f, 0f, null, false);
            }
        }
        catch (Exception ex)
        {
            TweakboxClientPlugin.Log.LogError("FPV drones: explosion failed: " + ex);
        }

        Destroy(gameObject);
    }

    private static ThrowWeap CreateWarhead()
    {
        return Singleton<ItemFactory>.Instance.CreateItem(MongoID.Generate().ToString(), FpvDrones.WarheadTemplate, null) as ThrowWeap;
    }

    // The flash, smoke and bang, everywhere. On a co-op client also this player's own screen shake and concussion, which the
    // host's explosion can't give them.
    private static void ExplosionEffect(Vector3 position, Vector3 normal, bool coopClient)
    {
        try
        {
            ThrowWeap warhead = CreateWarhead();
            if (warhead == null)
            {
                return;
            }

            if (!string.IsNullOrEmpty(warhead.ExplosionEffectType))
            {
                Singleton<Effects>.Instance.EmitGrenade(warhead.ExplosionEffectType, position, normal, 1f);
            }

            Player me = coopClient && Singleton<GameWorld>.Instantiated ? Singleton<GameWorld>.Instance.MainPlayer : null;
            if (me == null || !me.HealthController.IsAlive)
            {
                return;
            }

            float distance = Vector3.Distance(me.Position, position);
            float shake = Mathf.InverseLerp(warhead.MaxExplosionDistance * 3f, warhead.MinExplosionDistance / 2f, distance);
            if (shake > 0f)
            {
                me.ProceduralWeaponAnimation.StartCoroutine(me.ProceduralWeaponAnimation.ForceReact.GrenadeShake_CO(shake));
            }

            float contusion = Mathf.InverseLerp(warhead.Contusion.y, warhead.Contusion.x, distance) * warhead.Contusion.z;
            if (contusion > 2f && !Physics.Linecast(position + normal * 0.1f, me.PlayerBones.Head.position, LayersMaskController.GrenadeObstaclesColliderMask))
            {
                me.ActiveHealthController?.DoContusion(contusion, 1f);
            }
        }
        catch (Exception ex)
        {
            TweakboxClientPlugin.Log.LogError("FPV drones: explosion effect failed: " + ex);
        }
    }

    // Placeholder look until the real model's bundle exists: a dark X frame, four props, a warhead underneath.
    private void BuildPlaceholder()
    {
        Transform Part(PrimitiveType type, Vector3 pos, Vector3 scale, Color colour, Transform parent = null)
        {
            GameObject p = GameObject.CreatePrimitive(type);
            Destroy(p.GetComponent<Collider>());
            p.transform.SetParent(parent ?? transform, false);
            p.transform.localPosition = pos;
            p.transform.localScale = scale;
            Renderer r = p.GetComponent<Renderer>();
            if (r != null && r.material != null)
            {
                r.material.color = colour;
            }

            return p.transform;
        }

        Color carbon = new(0.08f, 0.08f, 0.09f), olive = new(0.25f, 0.28f, 0.17f), prop = new(0.12f, 0.12f, 0.12f);
        Part(PrimitiveType.Cube, Vector3.zero, new Vector3(0.09f, 0.04f, 0.14f), carbon);
        var props = new List<Transform>();
        foreach (float sx in new[] { -1f, 1f })
        {
            foreach (float sz in new[] { -1f, 1f })
            {
                Vector3 motor = new(sx * 0.105f, 0.01f, sz * 0.105f);
                Transform arm = Part(PrimitiveType.Cube, motor * 0.5f, new Vector3(0.02f, 0.008f, 0.16f), carbon);
                arm.localRotation = Quaternion.Euler(0f, sx * sz * 45f, 0f);
                Part(PrimitiveType.Cylinder, motor, new Vector3(0.035f, 0.012f, 0.035f), carbon);
                props.Add(Part(PrimitiveType.Cylinder, motor + Vector3.up * 0.016f, new Vector3(0.17f, 0.001f, 0.17f), prop));
            }
        }

        Transform warhead = Part(PrimitiveType.Cylinder, new Vector3(0f, -0.05f, 0.08f), new Vector3(0.085f, 0.16f, 0.085f), olive);
        warhead.localRotation = Quaternion.Euler(90f, 0f, 0f);
        Part(PrimitiveType.Sphere, new Vector3(0f, -0.05f, 0.25f), new Vector3(0.06f, 0.06f, 0.09f), olive);
        _props = props.ToArray();
        _spin = new[] { 1f, -1f, -1f, 1f };
    }

    // The real model: the bundle's body as exported, and a copy of the right prop type on each motor. The base bundle's own
    // colliders, LOD group and scripts go (our hit box is separate).
    private bool BuildModel()
    {
        GameObject model = Instantiate(FpvModel.Prefab, transform, false);
        Transform Named(Func<string, bool> match) => model.GetComponentsInChildren<Transform>(true).FirstOrDefault(t => match(t.name));
        Transform body = Named(n => n.EndsWith("_LOD0") && !n.Contains("_left") && !n.Contains("_right") && !n.Contains("_lock") && !n.Contains("_axis"));
        Transform cw = Named(n => n.EndsWith("_right_LOD0")), ccw = Named(n => n.EndsWith("_left_LOD0"));
        if (body == null || cw == null || ccw == null)
        {
            Destroy(model);
            TweakboxClientPlugin.Log.LogWarning("FPV drones: model parts not found, using the placeholder.");
            return false;
        }

        foreach (Collider c in model.GetComponentsInChildren<Collider>(true)) Destroy(c);
        foreach (LODGroup g in model.GetComponentsInChildren<LODGroup>(true)) Destroy(g);
        foreach (MonoBehaviour b in model.GetComponentsInChildren<MonoBehaviour>(true)) Destroy(b);
        Reset(body, transform);
        var props = new List<Transform>();
        var spin = new List<float>();
        foreach ((Vector3 hub, float dir) in FpvModel.Motors)
        {
            var pivot = new GameObject("FpvProp").transform;
            pivot.SetParent(transform, false);
            pivot.localPosition = hub;
            pivot.localRotation = Quaternion.Euler(0f, Random.Range(0f, 360f), 0f);
            Reset(Instantiate(dir > 0 ? cw : ccw), pivot);
            props.Add(pivot);
            spin.Add(dir);
        }

        Destroy(model);                                     // the rest: LOD1 copies, empty nodes
        _props = props.ToArray();
        _spin = spin.ToArray();
        return true;
    }

    private static void Reset(Transform t, Transform parent)
    {
        t.SetParent(parent, false);
        t.localPosition = Vector3.zero;
        t.localRotation = Quaternion.identity;
        t.localScale = Vector3.one;
    }

    private void AddHitBox()
    {
        // what bullets hit: a sphere on the map-geometry layer with a ballistic collider that tells us about hits
        var box = new GameObject("FpvDroneHitBox");
        box.transform.SetParent(transform, false);
        box.layer = LayerMask.NameToLayer("HighPolyCollider");
        var sphere = box.AddComponent<SphereCollider>();
        sphere.radius = 0.3f;                               // the whole prop span counts (shotgun pellets)
        _hitBox = sphere;
        var ballistic = box.AddComponent<BallisticCollider>();
        ballistic.OnHitAction += OnShot;
    }

    // A looping motor / prop buzz, made here: a few prop and motor harmonics plus a little noise.
    private static AudioClip MakeBuzz()
    {
        const int rate = 44100;
        const float length = 2f, f0 = 120f;               // 2 s holds a whole number of cycles of every partial -> seamless loop
        int n = (int)(rate * length);
        var data = new float[n];
        var rng = new System.Random(7);
        float noise = 0f;
        for (int i = 0; i < n; i++)
        {
            float t = i / (float)rate;
            float s = 0f;
            for (int k = 1; k <= 16; k++)
            {
                float a = 1f / Mathf.Pow(k, 0.9f) * (k == 3 || k == 6 ? 2.2f : 1f);   // 3-blade props: strong 3rd/6th
                s += a * Mathf.Sin(2f * Mathf.PI * f0 * k * t + k * 1.7f);
            }

            s += 0.6f * Mathf.Sin(2f * Mathf.PI * 1150f * t) * (0.7f + 0.3f * Mathf.Sin(2f * Mathf.PI * 9f * t));   // motor whine
            noise = noise * 0.85f + (float)(rng.NextDouble() * 2 - 1) * 0.15f;
            data[i] = s * 0.09f + noise * 0.5f;
        }

        AudioClip clip = AudioClip.Create("tweakbox_fpv_buzz", n, 1, rate, false);
        clip.SetData(data, 0);
        return clip;
    }
}

[HarmonyPatch(typeof(GameWorld), nameof(GameWorld.OnGameStarted))]
internal static class FpvRaidStartPatch
{
    private static void Postfix(GameWorld __instance)
    {
        try
        {
            FpvDirector.Instance?.OnRaidStarted(__instance);
        }
        catch (Exception e)
        {
            TweakboxClientPlugin.Log.LogWarning("FPV drones: raid start failed. " + e.Message);
        }
    }
}
