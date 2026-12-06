"""Allowlisted entry points for the in-game HUD hub (100% native Scaleform UI)."""
import services
import sims4.commands
from relationships.relationship_track import RelationshipTrack
from ui.ui_dialog_picker import SimPickerRow, UiSimPicker

from phase0_dialogue import localized, open_pie_chat, show_reply, sim_name
from townwhisper_contacts import read_contacts
from townwhisper_diagnostics import log
from townwhisper_settings import current


NATIVE_PANEL_PAGES = {
    "feed": "feed",
    "tree": "tree",
    "sim_editor": "sim",
    "coop": "coop",
    "ui_settings": "ui_config",
    "memory_v2": "memory",
    "memory_studio": "memory",
    "studio": "inbox",
    "inbox": "inbox",
}


def pick_sim(actor, callback, nearby=False, adults_only=False, include_actor=False):
    from phase0_dialogue import show_native_notice
    zone = services.current_zone()
    manager = services.sim_info_manager()
    if nearby:
        sims = [sim.sim_info for sim in manager.instanced_sims_gen() if sim.sim_info.is_human]
    else:
        sims = [item[0] for item in read_contacts(
            actor, manager.get, RelationshipTrack.FRIENDSHIP_TRACK, RelationshipTrack.ROMANCE_TRACK)]
        if include_actor:
            sims = [actor] + list(sims)
    if adults_only:
        from townwhisper_outcome import are_adults
        sims = [sim for sim in sims if are_adults(sim)]
    entries = {sim.sim_id: sim for sim in sims if include_actor or sim.sim_id != actor.sim_id}
    if not entries:
        show_native_notice(actor, actor, "Townwhisper", "Пока нет подходящих симов. Выберите знакомого на участке.")
        return
    picker = UiSimPicker.TunableFactory().default(
        actor, title=localized("Townwhisper"), text=localized("Выберите сима"),
        text_ok=localized("Открыть"), text_cancel=localized("Назад"), should_show_names=True,
    )
    for sim in sorted(entries.values(), key=lambda row: sim_name(row).casefold()):
        picker.add_row(SimPickerRow(sim.sim_id, name=localized(sim_name(sim))(), tag=sim.sim_id))

    def select(dialog):
        if not dialog.accepted or not current(actor, zone):
            return
        tags = dialog.get_result_tags()
        recipient = entries.get(tags[0]) if tags else None
        if recipient is None or manager.get(recipient.sim_id) is not recipient:
            show_native_notice(actor, actor, "Townwhisper", "Этот сим больше недоступен. Выберите другого.")
            return
        try:
            callback(actor, recipient)
        except (AttributeError, TypeError, ValueError, RuntimeError):
            show_native_notice(actor, recipient, "Townwhisper", "Игра не смогла выполнить выбранное действие.")

    picker.show_dialog(on_response=select)


def quick_social(actor, recipient, action):
    from phase0_dialogue import show_native_notice
    from townwhisper_diagnostics import log
    from townwhisper_in_person import try_speech_action
    from townwhisper_settings import get_setting

    if not get_setting("actions"):
        code, message = "ACTION_DISABLED", "Включите действия симов в настройках телефона [ACT-01]."
    elif not try_speech_action(action, actor.get_sim_instance(), recipient.get_sim_instance()):
        code, message = "ACTION_REJECTED", "Игра отклонила действие. Проверьте очередь и расстояние [ACT-02]."
    else:
        code, message = "ACTION_QUEUED", "Действие добавлено в очередь."
    log(code, message, action)
    show_native_notice(actor, recipient, "Townwhisper", message)


@sims4.commands.Command("townwhisper.hub", command_type=sims4.commands.CommandType.Live)
def hub_action(action: str = "", _connection=None):
    actor = services.active_sim_info()
    zone = services.current_zone()
    if actor is None or zone is None or not current(actor, zone):
        return
    if action in NATIVE_PANEL_PAGES:
        from townwhisper_phone import phone_home
        phone_home(NATIVE_PANEL_PAGES[action], _connection)
    elif action == "talk":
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
        from townwhisper_profile import erase_memory
        pick_sim(actor, lambda owner, contact: erase_memory(owner, contact, "last" if action == "undo" else "pair"))
    elif action == "story":
        from townwhisper_story_ui import offer_story_editor
        offer_story_editor(actor, zone, from_hub=True)
    elif action in ("settings", "preferences"):
        from townwhisper_settings import show_options
        show_options(actor)
    elif action in ("visit", "date"):
        from townwhisper_thread import open_thread
        from townwhisper_outcome import are_adults
        if action == "date" and not are_adults(actor):
            show_reply(actor, "Townwhisper", "Для этого сима доступно приглашение в гости.")
            return
        pick_sim(actor, lambda owner, contact: open_thread(owner, contact, from_hub=True, invitation_kind=action),
                 adults_only=action == "date")
