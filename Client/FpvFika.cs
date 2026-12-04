using System.Runtime.CompilerServices;
using Comfort.Common;
using Fika.Core.Main.Utils;
using Fika.Core.Modding;
using Fika.Core.Modding.Events;
using Fika.Core.Networking;
using Fika.Core.Networking.LiteNetLib;
using Fika.Core.Networking.LiteNetLib.Utils;
using UnityEngine;

namespace TweakboxClient;

// The only Fika-dependent code: registers the drone packet with each raid's Fika network and sends / receives it.
// Called only when Fika is installed (FpvNet.FikaLoaded), so the game never loads these Fika types otherwise.
internal static class FpvFika
{
    [MethodImpl(MethodImplOptions.NoInlining)]   // never compiled into callers: Fika may not be installed
    internal static void Init()
    {
        FikaEventDispatcher.SubscribeEvent<FikaNetworkManagerCreatedEvent>(OnNetworkCreated);
        FpvNet.FikaLoaded = true;
        TweakboxClientPlugin.Log.LogInfo("FPV drones: Fika found - drone strikes are shared in co-op.");
    }

    private static void OnNetworkCreated(FikaNetworkManagerCreatedEvent e)
    {
        e.Manager.RegisterPacket<FpvPacket>(OnPacket);
    }

    private static void OnPacket(FpvPacket packet)
    {
        FpvNet.Receive(packet.Message);
    }

    [MethodImpl(MethodImplOptions.NoInlining)]   // never compiled into callers: Fika may not be installed
    internal static bool IsClient()
    {
        return FikaBackendUtils.IsClient;
    }

    [MethodImpl(MethodImplOptions.NoInlining)]   // never compiled into callers: Fika may not be installed
    internal static bool IsHost()
    {
        return FikaBackendUtils.IsServer;
    }

    // Host: to every client. Client: to the host only.
    [MethodImpl(MethodImplOptions.NoInlining)]   // never compiled into callers: Fika may not be installed
    internal static void Send(FpvMessage message)
    {
        if (!Singleton<IFikaNetworkManager>.Instantiated)
        {
            return;
        }

        var packet = new FpvPacket { Message = message };
        DeliveryMethod method = message.Kind == FpvNet.State ? DeliveryMethod.Sequenced : DeliveryMethod.ReliableOrdered;
        Singleton<IFikaNetworkManager>.Instance.SendData(ref packet, method);
    }
}

internal struct FpvPacket : INetSerializable
{
    public FpvMessage Message;

    public void Serialize(NetDataWriter writer)
    {
        FpvMessage m = Message;
        writer.Put(m.Kind);
        writer.Put(m.Id);
        switch (m.Kind)
        {
            case FpvNet.State:
                Put(writer, m.Pos);
                Put(writer, m.Vel);
                writer.Put(m.Rot.x); writer.Put(m.Rot.y); writer.Put(m.Rot.z); writer.Put(m.Rot.w);
                writer.Put(m.Phase);
                break;
            case FpvNet.Explode:
                Put(writer, m.Pos);
                Put(writer, m.Vel);
                break;
            case FpvNet.Warn:
                writer.Put(m.ProfileId ?? "");
                break;
        }
    }

    public void Deserialize(NetDataReader reader)
    {
        var m = new FpvMessage { Kind = reader.GetByte(), Id = reader.GetInt() };
        switch (m.Kind)
        {
            case FpvNet.State:
                m.Pos = Get(reader);
                m.Vel = Get(reader);
                m.Rot = new Quaternion(reader.GetFloat(), reader.GetFloat(), reader.GetFloat(), reader.GetFloat());
                m.Phase = reader.GetByte();
                break;
            case FpvNet.Explode:
                m.Pos = Get(reader);
                m.Vel = Get(reader);
                break;
            case FpvNet.Warn:
                m.ProfileId = reader.GetString();
                break;
        }

        Message = m;
    }

    private static void Put(NetDataWriter writer, Vector3 v)
    {
        writer.Put(v.x); writer.Put(v.y); writer.Put(v.z);
    }

    private static Vector3 Get(NetDataReader reader)
    {
        return new Vector3(reader.GetFloat(), reader.GetFloat(), reader.GetFloat());
    }
}
