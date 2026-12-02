from uuid import uuid4

import services
import sims4.commands
from relationships.relationship_track import RelationshipTrack

from phase0_dialogue import sim_name
from townwhisper_diagnostics import log
from townwhisper_contacts import read_contacts
from townwhisper_contact_selection import resolve_choice, resolve_page
from townwhisper_native_speech import send_widget_frame
from townwhisper_speech_wire import HUD_PHONE_PREFIX, encode_contacts


_phone = None


class ContactSession:
    def __init__(self, actor, zone, contacts):
        self.actor = actor
        self.zone = zone
        self.contacts = contacts
        self.token = "c" + uuid4().hex
        self.page = 0

    def is_current(self):
        active = services.active_sim_info()
        return (_phone is self and services.current_zone() is self.zone
                and active is not None and active.sim_id == self.actor.sim_id)

    def show(self, page):
        frame = encode_contacts(self.token, page, self.contacts, HUD_PHONE_PREFIX)
        if send_widget_frame(self.actor, frame, self.is_current, HUD_PHONE_PREFIX):
            self.page = page
            return True
        return False


@sims4.commands.Command("townwhisper.phone_page", command_type=sims4.commands.CommandType.Live)
def phone_page(command: str = "", _connection=None):
    session = _phone
    if session is not None and session.is_current():
        page = resolve_page(session.token, session.page, session.contacts, command)
        if page is not None:
            session.show(page)


@sims4.commands.Command("townwhisper.phone_select", command_type=sims4.commands.CommandType.Live)
def phone_select(command: str = "", _connection=None):
    global _phone
    from phase0_dialogue import show_native_notice

    actor = services.active_sim_info()
    if actor is None:
        return
    session = _phone

    def reject(reason, message):
        log("CONTACT_REJECT", "Выбор контакта отклонён", reason)
        show_native_notice(actor, actor, "Townwhisper · Телефон", message)

    if session is None or not session.is_current():
        reject("inactive", "Список контактов устарел. Откройте «Общение» снова [TEL-01].")
        return
    choice, reason = resolve_choice(session.token, session.page, session.contacts, command)
    if reason is not None:
        reject(reason, "Нажатие не совпало с открытой страницей. Обновляю список [TEL-02].")
        session.show(session.page)
        return
    sim_id, action = choice
    recipient = services.sim_info_manager().get(sim_id)
    if recipient is None:
        reject("missing_sim", "Этого сима больше нет среди доступных контактов [TEL-03].")
        open_contacts(actor)
        return

    from townwhisper_thread import open_thread
    log("CONTACT_SELECT", "Контакт выбран", action)
    if open_thread(actor, recipient, from_hub=True, invitation_kind=action if action != "message" else None):
        _phone = None


def open_contacts(actor):
    global _phone
    zone = services.current_zone()
    active = services.active_sim_info()
    if zone is None or active is None or active.sim_id != actor.sim_id:
        return False
    manager = services.sim_info_manager()
    contacts = read_contacts(
        actor, manager.get, RelationshipTrack.FRIENDSHIP_TRACK, RelationshipTrack.ROMANCE_TRACK
    )
    _phone = ContactSession(actor, zone, [
        (sim.sim_id, sim_name(sim), friendship, romance) for sim, friendship, romance in contacts
    ])
    if _phone.show(0):
        return True
    _phone = None
    from phase0_dialogue import show_native_notice
    show_native_notice(actor, actor, "Townwhisper", "Контакты не открылись. Перезапустите игру с новым HUD [UI-01].")
    return False


@sims4.commands.Command("townwhisper.phone_home", command_type=sims4.commands.CommandType.Live)
def phone_home(page: str = "", _connection=None):
    from townwhisper_settings import show_options

    if page.startswith("erase-"):
        from townwhisper_profile import confirm_erase
        confirm_erase(page[6:])
        return
    actor = services.active_sim_info()
    if actor is None or page not in ("contacts", "settings"):
        return
    log("PHONE_OPEN", "Открыт раздел телефона", page)
    (open_contacts if page == "contacts" else show_options)(actor)
