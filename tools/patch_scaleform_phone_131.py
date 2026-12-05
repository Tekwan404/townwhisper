"""TownWhisper 1.3.1 — Idempotent Patcher for In-Game Scaleform Phone & `mod/townwhisper_phone.py`.

Wires all new apps directly into the IN-GAME Sims 4 Phone (`TownwhisperPhoneScreen.as`,
`HudConversation.as`, and `mod/townwhisper_phone.py`):
1. Adds 4 native in-game phone quick-buttons (`Лента`, `Связи`, `Кооп`, `Таймеры`) to `TownwhisperPhoneScreen.as`.
2. Routes `feed_v1`, `tree_v1`, `sim_studio_v1`, `coop_v1`, `ui_config_v1` in `HudConversation.as`
   directly to `TownwhisperInGamePanels.instance.handleFrame(...)`.
3. Routes `townwhisper.phone_home` pages (`feed`, `tree`, `sim`, `coop`, `ui_config`) in `mod/townwhisper_phone.py`
   directly to `townwhisper_ingame_ui` (zero browser!).
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

MARKER = "TOWNWHISPER_131_INGAME_PHONE"


def patch_phone_py(source: str) -> tuple[str, bool]:
    if MARKER in source:
        return source, False
    anchor = 'def phone_home(page: str = "", _connection=None):'
    if anchor not in source:
        return source, False
    injection = (
        anchor
        + f"\n    # {MARKER}\n"
        + '    if page in ("feed", "tree", "sim", "coop", "ui_config"):\n'
        + "        from townwhisper_ingame_ui import cmd_coop, cmd_feed, cmd_sim_profile, cmd_tree, cmd_ui_config\n"
        + '        if page == "feed": cmd_feed("open")\n'
        + '        elif page == "tree": cmd_tree("all")\n'
        + '        elif page == "sim": cmd_sim_profile("open")\n'
        + '        elif page == "coop": cmd_coop("open")\n'
        + '        elif page == "ui_config": cmd_ui_config("open")\n'
        + "        return\n"
    )
    updated = source.replace(anchor, injection, 1)
    ast.parse(updated, feature_version=(3, 7))
    return updated, True


def patch_phone_screen_as(source: str) -> tuple[str, bool]:
    if MARKER in source:
        return source, False
    anchor = 'dockApp("settings"'
    if anchor not in source:
        return source, False
    extra = (
        f"// {MARKER}: native in-game phone quick apps (TownFeed, Tree, Co-op, UI Timers)\n"
        '            pill("Лента", 12, 46, 70, function():void { CommunicationManager.PostServerCommand("townwhisper.phone_home", "feed"); });\n'
        '            pill("Связи", 88, 46, 70, function():void { CommunicationManager.PostServerCommand("townwhisper.phone_home", "tree"); });\n'
        '            pill("Кооп", 164, 46, 70, function():void { CommunicationManager.PostServerCommand("townwhisper.phone_home", "coop"); });\n'
        '            pill("Таймеры", 240, 46, 76, function():void { CommunicationManager.PostServerCommand("townwhisper.phone_home", "ui_config"); });\n'
        "            " + anchor
    )
    return source.replace(anchor, extra, 1), True


def patch_hud_conversation_as(source: str) -> tuple[str, bool]:
    if MARKER in source:
        return source, False
    # Route incoming dialogue frames to TownwhisperInGamePanels before standard handling
    for needle in ("var kind:String = fields[0];", "var kind:String = String(fields[0]);"):
        if needle in source:
            hook = (
                needle
                + f"\n            // {MARKER}\n"
                + "            if (TownwhisperInGamePanels.instance.handleFrame(kind, fields.slice(1))) return;\n"
            )
            return source.replace(needle, hook, 1), True
    return source, False


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python patch_scaleform_phone_131.py PATH/TO/REPO")
    repo = Path(sys.argv[1])
    targets = [
        (repo / "mod" / "townwhisper_phone.py", patch_phone_py),
        (repo / "ui" / "scaleform" / "TownwhisperPhoneScreen.as", patch_phone_screen_as),
        (repo / "ui" / "scaleform" / "HudConversation.as", patch_hud_conversation_as),
    ]
    for path, fn in targets:
        if not path.exists():
            print("Skipped (not found):", path)
            continue
        orig = path.read_text(encoding="utf-8")
        updated, changed = fn(orig)
        if changed:
            bak = path.with_suffix(path.suffix + ".bak")
            if not bak.exists():
                bak.write_text(orig, encoding="utf-8")
            path.write_text(updated, encoding="utf-8")
            print("Patched:", path)
        else:
            print("Already patched or anchor not needed:", path)


if __name__ == "__main__":
    main()
