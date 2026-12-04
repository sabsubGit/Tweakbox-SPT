using BepInEx;
using BepInEx.Bootstrap;
using BepInEx.Configuration;
using HarmonyLib;

namespace TweakboxClient;

[BepInPlugin("com.local.tweakbox.client", "Tweakbox Client", "1.5.1")]
[BepInDependency("com.fika.core", BepInDependency.DependencyFlags.SoftDependency)]   // optional: co-op drone strikes
public class TweakboxClientPlugin : BaseUnityPlugin
{
    // How long white flares burn. Applied in WhiteFlareLifetimePatch (see WhiteFlare.cs).
    internal static ConfigEntry<float> GunBurnSeconds;
    internal static ConfigEntry<float> HandheldBurnSeconds;
    internal static BepInEx.Logging.ManualLogSource Log;

    private void Awake()
    {
        Log = Logger;

        GunBurnSeconds = Config.Bind(
            "Flares",
            "Flare Gun Burn Time (seconds)",
            65f,
            new ConfigDescription(
                "How long a white flare fired from the SP-81 flare gun burns. Vanilla is 20 seconds. Red, green, yellow and acid green signal flares are unaffected.",
                new AcceptableValueRange<float>(5f, 600f)
            )
        );
        HandheldBurnSeconds = Config.Bind(
            "Flares",
            "Handheld Flare Burn Time (seconds)",
            80f,
            new ConfigDescription(
                "How long the single-use white handheld flare (RSP-30 / ROP-30) burns. Vanilla is 20 seconds.",
                new AcceptableValueRange<float>(5f, 600f)
            )
        );

        WhiteFlare.Bind(Config);
        AmmoPenLabels.Bind(Config);
        SpawnSpread.Bind(Config);
        EditScreenRotate.Bind(Config);
        gameObject.AddComponent<EditScreenRotate>();
        FpvDrones.Bind(Config);
        if (Chainloader.PluginInfos.ContainsKey("com.fika.core"))
        {
            FpvFika.Init();                         // only touches Fika when it is installed
        }

        gameObject.AddComponent<FpvDirector>();
#if TWEAKBOX_DEBUG
        DebugTools.Bind(Config);
        BotOverlay.Bind(Config);
        gameObject.AddComponent<BotOverlay>();   // on BepInEx's own persistent manager object, like the F12 menu
#endif

        new Harmony("com.local.tweakbox.client").PatchAll();
    }
}
