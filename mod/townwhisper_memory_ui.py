"""Read the latest exchanges on the phone."""
import re
import services
import sims4.commands
from uuid import uuid4

from townwhisper_branch import current_branch
from townwhisper_diagnostics import log
from townwhisper_forms import service_request
from townwhisper_native_speech import show_game_journal_detail, show_game_memory
from townwhisper_settings import current, get_setting


def outcome_labels(entry):
    kind, status = entry.get("promise_kind"), entry.get("promise_status")
    if kind == "visit" and status == "fulfilled":
        yield "Визит состоялся"
    elif kind == "phone_message" and status == "fulfilled":
        yield "Сообщение доставлено"
    elif status in ("pending", "claimed", "unfulfilled", "handed_off"):
        yield {"pending": "Запланировано", "claimed": "В обработке", "unfulfilled": "Не выполнено",
               "handed_off": "Передано игре"}[status]
    action = {"hug": "Объятие", "high_five": "Дать пять"}.get(entry.get("action"))
    action_outcome = {"queued": "в очереди", "rejected": "отклонено"}.get(entry.get("action_outcome"))
    if action and action_outcome:
        yield "{} · {}".format(action, action_outcome)


PAGE_SIZE = 6
_journal = None


def journal_entry(entry, actor_id, contact_name, mode="history"):
    stamp = ""
    if entry.get("occurred_at"):
        from townwhisper_phone import message_time
        try:
            stamp = " · " + message_time(entry["occurred_at"], include_day=True)
        except (TypeError, ValueError):
            pass
    if mode == "moments":
        return "Событие" + stamp, "Визит состоялся", entry.get("promise_subject") or "", "", ""
    channel = ("СМС" if entry.get("channel") == "phone" else "Разговор") + stamp
    first, second = ("Вы", contact_name) if entry.get("actor_sim_id") == str(actor_id) else (contact_name, "Вы")
    written = "" if entry.get("autonomous") else first + ": " + entry["player_message"]
    reply = second + ": " + entry["recipient_reply"]
    event = " · ".join(outcome_labels(entry))
    if entry.get("promise_subject"):
        event = " · ".join(filter(None, (event, entry["promise_subject"])))
    return channel, event, written, reply, entry.get("memory") or ""


class JournalSession:
    def __init__(self, actor, recipient, zone, branch, token, mode, profile_key, profile_current):
        from phase0_dialogue import sim_name

        self.actor, self.recipient = actor, recipient
        self.zone, self.branch, self.token = zone, branch, token
        self.key = uuid4().hex
        self.name = sim_name(recipient)
        self.mode, self.profile_key, self.profile_current = mode, profile_key, profile_current
        self.offset = 0
        self.has_more = False
        self.pending = False
        self.rows = []

    @property
    def page(self):
        return self.offset // PAGE_SIZE + 1

    def valid(self):
        return (_journal is self and current(self.actor, self.zone) and current_branch(services) == self.branch
                and services.sim_info_manager().get(self.recipient.sim_id) is self.recipient
                and (self.profile_current is None or self.profile_current()))

    def notify(self, text):
        from phase0_dialogue import show_native_notice

        log("MEMORY_ERROR" if "[" in text else "MEMORY_OPEN", text, "sim_id=" + str(self.recipient.sim_id))
        show_native_notice(self.actor, self.recipient, "Дневник · " + self.name, text)

    def unavailable(self):
        self.notify("Дневник не загрузился [UI-01].")

    def display(self):
        if not show_game_memory(self.actor, self.key, self.name, self.mode, self.page,
                                self.has_more, self.profile_key, self.rows, self.valid, self.unavailable):
            self.unavailable()

    def detail(self, mode, page, index):
        if self.pending or mode != self.mode or page != str(self.page) or index >= len(self.rows):
            return
        if not show_game_journal_detail(self.actor, self.key, self.name, self.rows[index],
                                        self.valid, self.unavailable):
            self.unavailable()

    def request(self, mode, offset):
        if self.pending:
            return
        self.pending = True
        scope = {"branch_id": self.branch, "actor_sim_id": str(self.actor.sim_id),
                 "sim_id": str(self.recipient.sim_id), "offset": offset}
        if mode == "moments":
            scope["view"] = "moments"

        def render(result):
            self.pending = False
            if result is None:
                error = ("Моменты недоступны. Проверьте версию локального сервера [MEM-03]."
                         if mode == "moments" else "Нет связи с сервисом памяти [NET-01].")
                self.notify(error)
                return
            self.mode, self.offset = mode, offset
            self.has_more = result.get("has_more", False)
            self.rows = [journal_entry(entry, self.actor.sim_id, self.name, mode) for entry in result["entries"]]
            self.display()

        service_request(self.actor, "/v1/memory/entries", scope, self.token, self.valid, render,
                        on_error=lambda _: render(None))


def close_journal():
    global _journal
    _journal = None


@sims4.commands.Command("townwhisper.journal_nav", command_type=sims4.commands.CommandType.Live)
def journal_nav(command: str = "", _connection=None):
    key, _, action = command.partition("x")
    session = _journal
    if session is None or key != session.key or not session.valid():
        return
    if action in ("close", "profile"):
        close_journal()
        if action == "profile" and session.profile_key:
            from townwhisper_profile import profile_nav
            profile_nav(session.profile_key + "xprofile")
    elif action == "older" and session.has_more:
        session.request(session.mode, session.offset + PAGE_SIZE)
    elif action == "newer" and session.offset:
        session.request(session.mode, session.offset - PAGE_SIZE)
    elif action in ("memory", "history", "moments") and action != session.mode:
        offset = 0 if "moments" in (action, session.mode) else session.offset
        session.request(action, offset)
    elif action == "list" and not session.pending:
        session.display()
    elif action.startswith("row-"):
        row = re.fullmatch(r"row-(memory|history|moments)-([0-9]+)-([0-5])", action)
        if row:
            session.detail(row[1], row[2], int(row[3]))


def open_memory_panel(actor, recipient, from_hub=False, profile_key=None, profile_current=None, mode="memory"):
    global _journal
    from phase0_dialogue import read_local_token, valid_token

    zone, branch, token = services.current_zone(), current_branch(services), read_local_token()
    session = JournalSession(actor, recipient, zone, branch, token, mode, profile_key, profile_current)
    if not get_setting("memory_panel") and not from_hub:
        session.notify("Включите память пары в настройках телефона [MEM-01].")
        return False
    if zone is None or branch is None or not valid_token(token):
        session.notify("Откройте сохранённую игру с настроенным локальным сервисом [MEM-02].")
        return False
    from townwhisper_thread import close_thread

    close_thread()
    _journal = session
    session.notify("Открываем дневник пары.")
    session.request(mode, 0)
    return True
