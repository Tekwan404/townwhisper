# Python 3.7 compatible (The Sims 4 runtime)
"""TownWhisper 1.3.1 — Native In-Game Hub Controller (Zero Browser Opening by Default).

Every button in `HudTownwhisper.as` opens a native in-game Scaleform screen directly inside The Sims 4:
- `feed` -> native TownFeed panel (`townwhisper.feed`)
- `tree` -> native Relationship & Gossip Tree (`townwhisper.tree`)
- `sim_editor` -> native Sim Customizer (`townwhisper.sim_profile`)
- `coop` -> native Co-op Room & Background Sync (`townwhisper.coop`)
- `ui_settings` -> native Bubble Timer / Dialogue Size / HUD Config (`townwhisper.ui_config`)
"""

import services
import sims4.commands
from ui.ui_dialog_picker import UiSimPicker

from townwhisper_diagnostics import log
from townwhisper_outcome import are_adults
from townwhisper_settings import get_setting, show_options


def pick_sim(actor, callback, nearby=False, adults_only=False):
    zone = services.current_zone()
    if actor is None or zone is None:
        return False

    dialog = UiSimPicker.TunableFactory().default(actor)
    sims_iter = (
        (sim.sim_info for sim in services.sim_info_manager().instanced_sims_gen())
        if nearby
        else services.sim_info_manager().get_all()
    )
    added = 0
    for candidate in sims_iter:
        if candidate is None or candidate.sim_id == actor.sim_id:
            continue
        if not getattr(candidate, "is_human", True):
            continue
        if adults_only and not are_adults(actor, candidate):
            continue
        try:
            dialog.add_row(candidate.sim_id)
            added += 1
        except Exception:
            continue

    if added == 0:
        from phase0_dialogue import show_native_notice
        show_native_notice(actor, actor, "TownWhisper", "Рядом нет подходящих симов для выбора.")
        return False

    def select(resp):
        if not getattr(resp, "accepted", False):
            return
        chosen_ids = getattr(resp, "get_result_tags", lambda: ())()
        if not chosen_ids:
            return
        contact = services.sim_info_manager().get(chosen_ids[0])
        if contact is not None:
            callback(actor, contact)

    dialog.add_listener(select)
    dialog.show_dialog()
    return True


def quick_social(actor, recipient, action):
    if not get_setting("actions"):
        from phase0_dialogue import show_native_notice
        show_native_notice(actor, actor, "TownWhisper", "Игровые действия отключены в настройках.")
        return False
    from townwhisper_in_person import try_speech_action
    return bool(try_speech_action(action, actor.get_sim_instance(), recipient.get_sim_instance()))


@sims4.commands.Command("townwhisper.hub", command_type=sims4.commands.CommandType.Live)
def hub_action(action: str = "", _connection=None):
    actor = services.active_sim_info()
    zone = services.current_zone()
    if actor is None or zone is None:
        return

    # Native IN-GAME Scaleform panels (no separate browser website!)
    if action == "feed":
        from townwhisper_ingame_ui import cmd_feed
        cmd_feed("open")
        return
    if action == "tree":
        from townwhisper_ingame_ui import cmd_tree
        cmd_tree("all")
        return
    if action == "sim_editor":
        from townwhisper_ingame_ui import cmd_sim_profile
        pick_sim(actor, lambda owner, contact: cmd_sim_profile("open", str(contact.sim_id)))
        return
    if action == "coop":
        from townwhisper_ingame_ui import cmd_coop
        cmd_coop("open")
        return
    if action == "ui_settings":
        from townwhisper_ingame_ui import cmd_ui_config
        cmd_ui_config("open")
        return

    if action == "talk":
        from phase0_dialogue import open_pie_chat
        pick_sim(actor, open_pie_chat, nearby=True)
    elif action in ("hug", "high_five"):
        pick_sim(actor, lambda owner, contact: quick_social(owner, contact, action), nearby=True)
    elif action == "messages":
        from townwhisper_thread import open_thread
        pick_sim(actor, lambda owner, contact: open_thread(owner, contact, from_hub=True))
    elif action == "memory":
        from townwhisper_memory_ui import open_memory_panel
        pick_sim(actor, lambda owner, contact: open_memory_panel(owner, contact, from_hub=True))
    elif action in ("undo", "reset"):
        from townwhisper_memory_ui import erase_memory
        mode = "last" if action == "undo" else "pair"
        pick_sim(actor, lambda owner, contact: erase_memory(owner, contact, mode))
    elif action == "story":
        from townwhisper_story_ui import offer_story_editor
        offer_story_editor(actor, zone, from_hub=True)
    elif action in ("settings", "preferences"):
        show_options(actor)
    elif action in ("visit", "date"):
        if action == "date" and not are_adults(actor):
            return
        from townwhisper_thread import open_thread
        pick_sim(
            actor,
            lambda owner, contact: open_thread(owner, contact, from_hub=True, invitation_kind=action),
            adults_only=(action == "date"),
        )
