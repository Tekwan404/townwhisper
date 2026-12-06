"""Allowlisted entry points for the separate HUD panel."""
import os
import webbrowser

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
}

STUDIO_SECTIONS = {
    "studio": "home",
    "memory_studio": "memory",
}


def studio_base_url():
    custom = os.environ.get("TOWNWHISPER_STUDIO_URL", "").strip().rstrip("/")
    if custom:
        return custom
    port = os.environ.get("TOWNWHISPER_API_PORT", "8765").strip() or "8765"
    return "http://127.0.0.1:{}/phone".format(port)


_studio_alarm = None


def open_studio_section(section="home", actor=None, zone=None):
    import alarms
    import clock
    from uuid import uuid4
    from phase0_context import collect_context, collect_scene
    from phase0_dialogue import read_local_token, show_native_notice, sim_name, valid_token
    from townwhisper_branch import current_branch
    from townwhisper_forms import service_request

    global _studio_alarm
    url = "{}#{}".format(studio_base_url(), section)
    branch, token = current_branch(services), read_local_token()

    def valid():
        return current(actor, zone) and current_branch(services) == branch

    if not branch or not valid_token(token):
        show_native_notice(actor, actor, "TownWhisper", "Откройте сохранение и проверьте связь с сервером.")
        return
    tracks = RelationshipTrack.FRIENDSHIP_TRACK, RelationshipTrack.ROMANCE_TRACK
    manager = services.sim_info_manager()
    session = str(uuid4())
    contacts = read_contacts(actor, manager.get, *tracks)[:24]
    payload = {
        "session_id": session, "actor_sim_id": str(actor.sim_id), "actor_name": sim_name(actor),
        "branch_id": branch,
        "contacts": [
            {"sim_id": str(sim.sim_id), "name": sim_name(sim), "friendship": friendship, "romance": romance,
             "game_context": collect_scene(collect_context(actor, sim, *tracks), sim, ())}
            for sim, friendship, romance in contacts
        ],
    }

    def opened(result):
        global _studio_alarm
        if not result or not result.get("opened"):
            show_native_notice(actor, actor, "TownWhisper", "Студия недоступна. Проверьте связь с сервером.")
            return
        if _studio_alarm is not None:
            alarms.cancel_alarm(_studio_alarm)

        def renew(alarm):
            global _studio_alarm
            if not valid():
                alarms.cancel_alarm(alarm)
                _studio_alarm = None
                return
            service_request(actor, "/v1/phone/lease", {"session_id": session, "active": True},
                            token, valid, lambda _: None, timeout=3)

        _studio_alarm = alarms.add_alarm_real_time(actor, clock.interval_in_real_seconds(2), renew,
                                                   repeating=True, cross_zone=True)
        try:
            webbrowser.open_new_tab(url)
        except (OSError, webbrowser.Error):
            show_native_notice(actor, actor, "TownWhisper", "Браузер не открылся.")

    service_request(actor, "/v1/phone/session", payload, token, valid, opened, timeout=5)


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
    elif action in STUDIO_SECTIONS:
        open_studio_section(STUDIO_SECTIONS[action], actor, zone)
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
