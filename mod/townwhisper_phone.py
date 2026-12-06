from datetime import datetime
from uuid import uuid4

import services
import sims4.commands
from relationships.relationship_track import RelationshipTrack

from phase0_dialogue import sim_name
from townwhisper_branch import current_branch
from townwhisper_diagnostics import log
from townwhisper_contacts import read_contacts
from townwhisper_contact_selection import resolve_choice, resolve_page
from townwhisper_native_speech import send_widget_frame
from townwhisper_slice import player_text
from townwhisper_speech_wire import CONTACTS_PER_PAGE, HUD_PHONE_PREFIX, encode_hud, encode_messenger_directory


_phone = None
_navigation = 0


def message_time(value, include_day=False):
    if not value:
        return ""
    timestamp = datetime.fromisoformat(value).astimezone()
    today = timestamp.date() == datetime.now().date()
    if include_day:
        return ("Сегодня" if today else timestamp.strftime("%d.%m")) + timestamp.strftime(" · %H:%M")
    return timestamp.strftime("%H:%M" if today else "%d.%m")


class ContactSession:
    def __init__(self, actor, zone, contacts, inbox=False):
        self.actor = actor
        self.zone = zone
        self.branch = current_branch(services)
        self.directory = contacts
        self.row_ids = {row[0]: index for index, row in enumerate(contacts)}
        self.contacts = contacts
        self.query = ""
        self.error = ""
        self.token = "c" + uuid4().hex
        self.page = 0
        self.inbox = inbox

    def is_current(self):
        active = services.active_sim_info()
        return (_phone is self and services.current_zone() is self.zone and current_branch(services) == self.branch
                and active is not None and active.sim_id == self.actor.sim_id)

    def show(self, page):
        frame = encode_messenger_directory(self.token, page, self.contacts, self.inbox, self.query, self.error, self.row_ids)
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


@sims4.commands.Command("townwhisper.phone_search", command_type=sims4.commands.CommandType.Live)
def phone_search(command: str = "", _connection=None):
    session = _phone
    token, _, encoded = command.partition("x")
    if session is None or token != session.token or not session.is_current() or len(encoded) > 160:
        return
    try:
        session.query = bytes.fromhex(encoded).decode("utf-16-be").strip()
    except ValueError:
        return
    query = session.query.casefold()
    session.contacts = [row for row in session.directory if query in row[1].casefold()]
    log("INBOX_SEARCH", "Список отфильтрован", "matches=" + str(len(session.contacts)))
    session.show(0)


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
        reject("inactive", "Список контактов устарел. Откройте «Сообщения» снова [TEL-01].")
        return
    start = session.page * CONTACTS_PER_PAGE
    shown_ids = {row[0] for row in session.contacts[start:start + CONTACTS_PER_PAGE]}
    choice, reason = resolve_choice(session.token, session.page, session.directory, command, shown_ids)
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
        (sim.sim_id, sim_name(sim), "", "", False) for sim, _, _ in contacts
    ])
    if _phone.show(0):
        return True
    _phone = None
    from phase0_dialogue import show_native_notice
    show_native_notice(actor, actor, "Townwhisper", "Контакты не открылись. Перезапустите игру с новым HUD [UI-01].")
    return False


@sims4.commands.Command("townwhisper.phone_home", command_type=sims4.commands.CommandType.Live)
def phone_home(page: str = "", _connection=None):
    global _navigation, _phone
    from townwhisper_settings import close_appearance, show_options

    if page.startswith("erase-"):
        from townwhisper_profile import confirm_erase
        confirm_erase(page[6:])
        return
    actor = services.active_sim_info()
    if actor is None:
        return
    if page in ("feed", "tree", "sim", "coop", "ui_config", "memory"):
        _navigation += 1
        close_appearance()
        from townwhisper_profile import close_profile
        from townwhisper_thread import close_thread
        from townwhisper_ingame_ui import cmd_coop, cmd_feed, cmd_memory, cmd_sim_profile, cmd_tree, cmd_ui_config
        close_profile()
        close_thread()
        _phone = None
        log("PHONE_OPEN", "Открыт нативный экран телефона", page)
        if page == "feed":
            cmd_feed("open")
        elif page == "tree":
            cmd_tree("all")
        elif page == "sim":
            cmd_sim_profile("open")
        elif page == "coop":
            cmd_coop("open")
        elif page == "ui_config":
            cmd_ui_config("open")
        elif page == "memory":
            cmd_memory("open")
        return
    if page not in ("contacts", "settings", "inbox", "badge", "clock", "home"):
        return
    if page == "badge":
        open_inbox(actor, badge_only=True)
        return
    if page == "clock":
        from townwhisper_settings import current
        zone = services.current_zone()
        clock = services.game_clock_service()
        if clock is not None and zone is not None:
            now = clock.now()
            day_names = ("Вс", "Пн", "Вт", "Ср", "Чт", "Пт", "Сб")
            try:
                day_idx = int(now.day()) % 7
            except (AttributeError, TypeError, ValueError):
                day_idx = 0
            try:
                mood_obj = actor.get_mood()
                mood_key = getattr(mood_obj, "__name__", "fine").replace("mood_", "")
            except (AttributeError, TypeError):
                mood_key = "fine"
            value = "{:02}:{:02}|{}|{}".format(now.hour(), now.minute(), day_names[day_idx], mood_key)
            frame = encode_hud(HUD_PHONE_PREFIX, "home_clock", value)
            send_widget_frame(actor, frame, lambda: current(actor, zone), HUD_PHONE_PREFIX)
        return
    _navigation += 1
    close_appearance()
    from townwhisper_profile import close_profile
    from townwhisper_thread import close_thread
    from townwhisper_ingame_ui import close_active_panel
    close_profile()
    close_thread()
    close_active_panel()
    if page == "home":
        _phone = None
        return
    log("PHONE_OPEN", "Открыт раздел телефона", page)
    {"contacts": open_contacts, "settings": show_options, "inbox": open_inbox}[page](actor)

def open_inbox(actor, badge_only=False):
    from phase0_dialogue import read_local_token, show_native_notice, valid_token
    from townwhisper_forms import service_request
    from townwhisper_settings import current
    from townwhisper_thread import unsynced_threads

    zone, branch, token = services.current_zone(), current_branch(services), read_local_token()
    revision = _navigation

    def valid():
        return current(actor, zone) and current_branch(services) == branch and (badge_only or revision == _navigation)

    def notify(text):
        show_native_notice(actor, actor, "Сообщения Townwhisper", text)

    def render(result, error="Переписка недоступна [NET-01]"):
        global _phone
        if result is not None:
            rows = result["threads"]
            count = sum(row["unread"] for row in rows)
            frame = encode_hud(HUD_PHONE_PREFIX, "messenger_badge", count)
            send_widget_frame(actor, frame, valid, HUD_PHONE_PREFIX)
        if badge_only:
            return
        manager = services.sim_info_manager()
        unsynced = unsynced_threads(branch, actor.sim_id)
        contacts = []
        for sim_id, (preview, status) in reversed(tuple(unsynced.items())):
            recipient = manager.get(sim_id)
            if recipient is not None:
                contacts.append((sim_id, sim_name(recipient), preview, status, False))
        if result is not None:
            existing = {row[0]: index for index, row in enumerate(contacts)}
            for row in rows:
                sim_id = int(row["sim_id"])
                recipient = manager.get(sim_id)
                if sim_id in existing:
                    index = existing[sim_id]
                    contacts[index] = (*contacts[index][:-1], row["unread"])
                elif recipient is not None:
                    contacts.append((sim_id, sim_name(recipient), row["preview"], message_time(row["sent_at"]),
                                     row["unread"]))
                else:
                    log("CONTACT_REJECT", "Сим из переписки отсутствует", "missing_sim sim_id=" + str(sim_id))
        _phone = ContactSession(actor, zone, contacts, inbox=True)
        if result is None:
            _phone.error = player_text(error)
            log("INBOX_ERROR", _phone.error)
        if not _phone.show(0):
            notify("Экран сообщений не загрузился [UI-01].")

    if branch is None or not valid_token(token):
        if not badge_only:
            render(None, "Откройте сохранение с настроенным сервером [SMS-02].")
        return
    service_request(actor, "/v1/phone/inbox", {"branch_id": branch, "actor_sim_id": str(actor.sim_id), "messenger": True},
                    token, valid, render)


@sims4.commands.Command("townwhisper.phone_toggle", command_type=sims4.commands.CommandType.Live)
def phone_toggle(_connection=None):
    if services.active_sim_info() is not None:
        log("PHONE_TOGGLE", "Запрошено открытие телефона")
        sims4.commands.execute("interactions.phone_choices", _connection)
