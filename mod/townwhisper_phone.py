from uuid import uuid4

import services
import sims4.commands
from relationships.relationship_track import RelationshipTrack
from ui.ui_dialog_picker import SimPickerRow, UiSimPicker

from phase0_dialogue import localized, show_reply, sim_name
from townwhisper_contacts import describe_relationship, read_contacts
from townwhisper_native_speech import send_widget_frame
from townwhisper_speech_wire import CONTACTS_PER_PAGE, HUD_PHONE_PREFIX, PREFIX, encode_contacts


_phone = None


class ContactSession:
    def __init__(self, actor, zone, contacts):
        self.actor = actor
        self.zone = zone
        self.contacts = contacts
        self.token = uuid4().hex
        self.page = 0
        self.prefix = None

    def is_current(self):
        active = services.active_sim_info()
        return (_phone is self and services.current_zone() is self.zone
                and active is not None and active.sim_id == self.actor.sim_id)

    def show(self, page):
        for prefix in (self.prefix,) if self.prefix else (HUD_PHONE_PREFIX, PREFIX):
            try:
                frame = encode_contacts(self.token, page, self.contacts, prefix)
            except ValueError:
                return False
            if send_widget_frame(self.actor, frame, self.is_current, prefix):
                self.prefix = prefix
                self.page = page
                return True
        return False


@sims4.commands.Command("townwhisper.phone_page", command_type=sims4.commands.CommandType.Live)
def phone_page(token: str = "", direction: int = 0, _connection=None):
    session = _phone
    if session is not None and token == session.token and direction in (-1, 1):
        session.show(session.page + direction)


@sims4.commands.Command("townwhisper.phone_select", command_type=sims4.commands.CommandType.Live)
def phone_select(token: str = "", contact_id: str = "", action: str = "message", _connection=None):
    global _phone
    from phase0_dialogue import show_native_notice

    session = _phone
    if session is None or token != session.token or not session.is_current() or action not in ("message", "visit", "date"):
        actor = services.active_sim_info()
        if actor is not None:
            show_native_notice(actor, actor, "Townwhisper · Телефон", "Контакт недоступен. Откройте телефон заново.")
        return
    start = session.page * CONTACTS_PER_PAGE
    for sim_id, _, friendship, romance in session.contacts[start:start + CONTACTS_PER_PAGE]:
        if str(sim_id) == contact_id:
            _phone = None
            recipient = services.sim_info_manager().get(sim_id)
            if recipient is None:
                show_native_notice(session.actor, session.actor, "Townwhisper · Телефон", "Этот контакт больше недоступен.")
            elif action == "message":
                open_contact(session.actor, recipient, describe_relationship(friendship, romance))
            else:
                from townwhisper_thread import open_thread
                open_thread(session.actor, recipient, from_hub=True, invitation_kind=action)
            return
    show_native_notice(session.actor, session.actor, "Townwhisper · Телефон", "Выберите контакт из открытого списка.")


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
    if not contacts:
        show_reply(actor, "Townwhisper · Контакты", "Здесь появятся знакомые активного сима.")
        return True

    descriptions = {}
    picker = UiSimPicker.TunableFactory().default(
        actor,
        title=localized("Townwhisper · Контакты"),
        text=localized("Кому написать?"),
        text_ok=localized("Написать"),
        text_cancel=localized("Закрыть"),
        should_show_names=True,
    )
    for sim, friendship, romance in contacts:
        description = describe_relationship(friendship, romance)
        descriptions[sim.sim_id] = description
        picker.add_row(SimPickerRow(
            sim.sim_id, name=localized(sim_name(sim))(), row_description=localized(description)(), tag=sim.sim_id
        ))

    def on_select(dialog):
        if not dialog.accepted or services.current_zone() is not zone:
            return
        selected = dialog.get_result_tags()
        if not selected or selected[0] not in descriptions:
            return
        sim_id = selected[0]
        recipient = services.sim_info_manager().get(sim_id)
        if recipient is not None:
            open_contact(actor, recipient, descriptions[sim_id])

    picker.show_dialog(on_response=on_select)
    return True


def open_contact(actor, recipient, description):
    from townwhisper_thread import open_thread
    return open_thread(actor, recipient, from_hub=True)
