using System;
using BepInEx.Configuration;

namespace TweakboxClient;

// The F12 configuration manager looks for a class with this name (by reflection) in the tags of a setting.
internal sealed class ConfigurationManagerAttributes
{
    public Action<ConfigEntryBase> CustomDrawer;
    public bool? HideDefaultButton;
    public bool? HideSettingName;
    public int? Order;
}
