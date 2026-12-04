using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using BepInEx.Configuration;
using EFT.UI;
using EFT.UI.WeaponModding;
using HarmonyLib;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;

namespace TweakboxClient;

// Drag-to-rotate in the Edit Build and weapon modding screens. The game starts rotating only when Unity's UI reports a drag
// that began on the screen's background (a DragTrigger on its viewporter); on the host's Linux / Proton setup that never fires
// (the arrow keys, which rotate through Input.GetKey, do work). This rotates the preview from the mouse movement itself while
// the left button is held on the background, through the same WeaponPreview.Rotate + UpdatePositions the game uses, and
// stands aside as soon as the game's own drag is running. The first click in a screen logs what the UI has under the mouse.
internal sealed class EditScreenRotate : MonoBehaviour
{
    internal static ConfigEntry<bool> Enabled;

    private MonoBehaviour _screen;          // the open EditBuildScreen / WeaponModdingScreen
    private bool _dragging, _moved, _logged;
    private Vector3 _start, _last;
    private static readonly Dictionary<System.Type, FieldInfo> RotatingField = new();

    internal static void Bind(ConfigFile config)
    {
        Enabled = config.Bind(
            "Interface",
            "Drag To Rotate In Edit Screens",
            true,
            "Turn the weapon in the Edit Build and modding screens by holding the left mouse button on the background and moving the mouse, for setups where the game's own drag-rotate doesn't respond. The arrow keys rotate it too."
        );
    }

    private void Update()
    {
        if (!Enabled.Value)
        {
            return;
        }

        // menus only (the cursor is hidden in raid, so firing never pays for the screen lookup)
        if (Input.GetMouseButtonDown(0) && Cursor.visible)
        {
            if (_screen == null || !_screen.isActiveAndEnabled)
            {
                _screen = OpenScreen();
            }

            _dragging = _screen != null && !OverControl();
            _start = _last = Input.mousePosition;
            _moved = false;
        }

        if (_dragging && Input.GetMouseButton(0))
        {
            if (_screen == null || !_screen.isActiveAndEnabled || GameIsRotating(_screen))
            {
                _dragging = false;
                return;
            }

            Vector3 delta = Input.mousePosition - _last;
            _last = Input.mousePosition;
            if (!_moved && (Input.mousePosition - _start).magnitude < 4f)
            {
                return;                     // a click, not a drag (yet)
            }

            _moved = true;
            // the same scale as the game's own drag (axes x2, Rotate x0.3), with one mouse pixel ~ one axis unit
            Rotate(_screen, delta.x * 2f, -delta.y * 2f);
        }

        if (Input.GetMouseButtonUp(0))
        {
            _dragging = false;
        }
    }

    // The open screen, straight from CommonUI (which holds both). No scene search here: this runs on every left click in the
    // menus, and a FindObjectsOfType hitch there pushed the second click of a double-click past Unity's 0.3 s window, so
    // double-click (item details / open / use) stopped working.
    private MonoBehaviour OpenScreen()
    {
        MonoBehaviour screen = null;
        if (MonoBehaviourSingleton<CommonUI>.Exist(out CommonUI ui))
        {
            if (ui.EditBuildScreen != null && ui.EditBuildScreen.isActiveAndEnabled)
            {
                screen = ui.EditBuildScreen;
            }
            else if (ui.WeaponModdingScreen != null && ui.WeaponModdingScreen.isActiveAndEnabled)
            {
                screen = ui.WeaponModdingScreen;
            }
        }

        if (screen == null)
        {
            _logged = false;
        }

        return screen;
    }

    // True when the press landed on something the player interacts with (a slot, an item, a button, a toggle, a scroll bar):
    // those keep their own drag / click. Also logs, once per screen, what the UI has under the mouse.
    private bool OverControl()
    {
        if (EventSystem.current == null)
        {
            return false;
        }

        var hits = new List<RaycastResult>();
        EventSystem.current.RaycastAll(new PointerEventData(EventSystem.current) { position = Input.mousePosition }, hits);
        if (!_logged)
        {
            _logged = true;
            TweakboxClientPlugin.Log.LogInfo("Edit screen: UI under the mouse (top first): "
                + string.Join(" | ", hits.Take(6).Select(h => $"{h.gameObject.name} [{h.gameObject.transform.root.name}]")));
        }

        return hits.Any(h => h.gameObject.GetComponentInParent<Selectable>() != null
            || h.gameObject.GetComponentInParent<ModdingScreenSlotView>() != null
            || h.gameObject.GetComponentInParent<EFT.UI.DragAndDrop.ItemView>() != null);
    }

    private static bool GameIsRotating(MonoBehaviour screen)
    {
        System.Type type = screen.GetType();
        if (!RotatingField.TryGetValue(type, out FieldInfo field))
        {
            RotatingField[type] = field = AccessTools.Field(type, "_isRotating");
        }

        return field != null && (bool)field.GetValue(screen);
    }

    private static void Rotate(MonoBehaviour screen, float yaw, float tilt)
    {
        switch (screen)
        {
            case EditBuildScreen edit:
                edit._weaponPreview.Rotate(yaw, tilt);
                edit.UpdatePositions();
                break;
            case WeaponModdingScreen modding:
                modding._weaponPreview.Rotate(yaw, tilt);
                modding.UpdatePositions();
                break;
        }
    }
}
