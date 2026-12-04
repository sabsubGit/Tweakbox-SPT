using UnityEngine;

namespace TweakboxClient;

// Co-op plumbing for the FPV drones. Fika is optional: this class never touches a Fika type, so Tweakbox still loads without
// Fika; FpvFika (the only file that does) is called only once FikaLoaded is set.
//
// Who does what in a Fika raid:
//   host    plans the strikes, picks a random player who is outdoors under open sky, flies the drone and sends its position
//           about 15 times a second, and runs the explosion's DAMAGE - like Fika's own artillery and mines, the host
//           works out the blast for everyone and Fika hands each player their share. Takes "shot down" reports.
//   clients show the same drone (a "puppet" that follows the host's positions), play the explosion's effect and sound, and
//           report when their own player hits the drone.
//   target  whoever the drone comes for gets The Eye's early warning on their own screen.
internal static class FpvNet
{
    internal const byte State = 0, Explode = 1, Remove = 2, Warn = 3, Hit = 4;

    internal static bool FikaLoaded;                        // set at plugin start when Fika is installed

    internal static bool IsClient => FikaLoaded && FpvFika.IsClient();
    internal static bool IsHost => FikaLoaded && FpvFika.IsHost();

    internal static void Send(FpvMessage message)
    {
        if (FikaLoaded)
        {
            FpvFika.Send(message);
        }
    }

    // Called from Fika's network loop (Unity's main thread).
    internal static void Receive(FpvMessage m)
    {
        try
        {
            switch (m.Kind)
            {
                case State when IsClient:
                    FpvDrone.OnNetState(m);
                    break;
                case Explode when IsClient:
                    FpvDrone.OnNetExplode(m);
                    break;
                case Remove when IsClient:
                    FpvDrone.OnNetRemove(m.Id);
                    break;
                case Warn when IsClient:
                    FpvDirector.Instance?.OnNetWarn(m.ProfileId);
                    break;
                case Hit when !IsClient:
                    FpvDrone.OnNetHit(m.Id);
                    break;
            }
        }
        catch (System.Exception e)
        {
            TweakboxClientPlugin.Log.LogWarning($"FPV drones: network message {m.Kind} failed. " + e.Message);
        }
    }
}

// One drone message. State: Pos / Vel / Rot / Phase (0 approach, 1 circling, 2 dive, 3 falling). Explode: Pos + Vel = the
// surface normal. Warn: ProfileId = the target. Hit / Remove: just the drone's Id.
internal struct FpvMessage
{
    public byte Kind;
    public int Id;
    public Vector3 Pos, Vel;
    public Quaternion Rot;
    public byte Phase;
    public string ProfileId;
}
