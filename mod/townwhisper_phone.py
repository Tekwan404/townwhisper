from time import monotonic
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
_inbox_verified = None


def stock_replacement_ready(actor):
    return (_inbox_verified is not None and _inbox_verified[:2] == (services.current_zone(), actor.sim_id)
            and monotonic() - _inbox_verified[2] < 600)


class ContactSession:
    def __init__(self, actor, zone, contacts, inbox=False):
        self.actor = actor
        self.zone = zone
        self.contacts = contacts
        self.token = "c" + uuid4().hex
        self.page = 0
        self.inbox = inbox

    def is_current(self):
        active = services.active_sim_info()
        return (_phone is self and services.current_zone() is self.zone
                and active is not None and active.sim_id == self.actor.sim_id)

    def show(self, page):
        frame = encode_contacts(self.token, page, self.contacts, HUD_PHONE_PREFIX, self.inbox)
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
        log("CONTACT_REJECT", "Активный сим не выбран [TEL-00]", "sim_id=unknown")
        return
    session = _phone

    def reject(reason, message, sim_id=None):
        log("CONTACT_REJECT", message, "{} actor_id={} sim_id={}".format(reason, actor.sim_id, sim_id or "unknown"))
        show_native_notice(actor, actor, "Townwhisper · Телефон", message)

    if session is None or not session.is_current():
        reject("inactive", "Список контактов устарел. Откройте «Общение» снова [TEL-01].")
        return
    choice, reason = resolve_choice(session.token, session.page, session.contacts, command)
    if reason is not None:
        messages = {
            "malformed": "Игра не прочитала команду контакта [TEL-02].",
            "session": "Открыт другой список контактов [TEL-04].",
            "row": "Строка не относится к текущей странице [TEL-05].",
        }
        reject(reason, messages[reason])
        session.show(session.page)
        return
    sim_id, action = choice
    recipient = services.sim_info_manager().get(sim_id)
    if recipient is None:
        reject("missing_sim", "Этого сима больше нет среди доступных контактов [TEL-03].", sim_id)
        open_contacts(actor)
        return

    from townwhisper_thread import open_thread
    log("CONTACT_SELECT", "Контакт выбран", "{} sim_id={}".format(action, sim_id))
    show_native_notice(actor, recipient, "Townwhisper", "Открываем переписку.")
    if open_thread(actor, recipient, from_hub=True, invitation_kind=action if action != "message" else None):
        _phone = None


def open_contacts(actor):
    global _phone
    zone = services.current_zone()
    active = services.active_sim_info()
    if zone is None or active is None or active.sim_id != actor.sim_id:
        log("CONTACT_REJECT", "Список контактов недоступен [TEL-06]", "actor_id=" + str(actor.sim_id))
        return False
    manager = services.sim_info_manager()
    household = actor.household.sim_info_gen() if actor.household is not None else ()
    contacts = read_contacts(
        actor, manager.get, RelationshipTrack.FRIENDSHIP_TRACK, RelationshipTrack.ROMANCE_TRACK,
        household_members=household,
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
    if actor is None or page not in ("contacts", "settings", "inbox"):
        return
    log("PHONE_OPEN", "Открыт раздел телефона", page)
    {"contacts": open_contacts, "settings": show_options, "inbox": open_inbox}[page](actor)

def open_inbox(actor):
    from phase0_dialogue import read_local_token, show_native_notice, valid_token
    from townwhisper_branch import current_branch
    from townwhisper_forms import service_request
    from townwhisper_settings import current

    zone, branch, token = services.current_zone(), current_branch(services), read_local_token()

    def notify(text):
        show_native_notice(actor, actor, "Сообщения Townwhisper", text)

    if branch is None or not valid_token(token):
        log("INBOX_ERROR", "Нет сохранения или локального ключа")
        notify("Откройте сохранение с настроенным сервером [SMS-02].")
        return

    def render(result):
        global _phone, _inbox_verified
        if result is None:
            _inbox_verified = None
            log("INBOX_ERROR", "Список диалогов недоступен")
            notify("Нет связи с сервисом переписки [NET-01].")
            return
        manager = services.sim_info_manager()
        contacts = []
        for row in result["threads"]:
            sim_id = int(row["sim_id"])
            recipient = manager.get(sim_id)
            if recipient is not None:
                contacts.append((sim_id, sim_name(recipient), int(row["unread"]), 0))
            else:
                log("CONTACT_REJECT", "Сим из переписки отсутствует", "missing_sim sim_id=" + str(sim_id))
        _phone = ContactSession(actor, zone, contacts, inbox=True)
        if _phone.show(0):
            _inbox_verified = (zone, actor.sim_id, monotonic()) if result.get("can_replace_stock") else None
        else:
            _inbox_verified = None
            log("INBOX_ERROR", "Интерфейс телефона недоступен")
            notify("Экран сообщений не загрузился [UI-01].")

    notify("Загружаем сообщения.")
    service_request(actor, "/v1/phone/inbox", {"branch_id": branch, "actor_sim_id": str(actor.sim_id)},
                    token, lambda: current(actor, zone) and current_branch(services) == branch, render)

@sims4.commands.Command("townwhisper.phone_toggle", command_type=sims4.commands.CommandType.Live)
def phone_toggle(_connection=None):
    if services.active_sim_info() is not None:
        log("PHONE_TOGGLE", "Запрошено открытие телефона")
        sims4.commands.execute("interactions.phone_choices", _connection)
