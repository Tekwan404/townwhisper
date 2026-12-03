from time import monotonic

import services
import sims4.commands
from relationships.relationship_track import RelationshipTrack
from uuid import uuid4

from phase0_context import collect_context
from phase0_wire import exchange, normalize_prompt
from townwhisper_branch import current_branch
from townwhisper_diagnostics import log
from townwhisper_forms import service_request
from townwhisper_native_speech import send_widget_frame, show_hub_status
from townwhisper_settings import current, get_setting
from townwhisper_speech_wire import HUD_DIALOGUE_PREFIX, decode_compose_command, encode_hud

_thread = None
_inflight = {}
_failed_outgoing = {}
MAX_FAILED_THREADS = 16


class PhoneSession:
    def __init__(self, actor, recipient, token, zone, branch, from_hub=False, invitation_kind=None):
        self.actor, self.recipient, self.token, self.zone, self.branch = actor, recipient, token, zone, branch
        self.from_hub = from_hub
        self.invitation_kind = invitation_kind
        self.key = uuid4().hex
        self.parts = []
        self.scope = {"branch_id": branch, "actor_sim_id": str(actor.sim_id), "sim_id": str(recipient.sim_id)}
        self.request_key = (branch, actor.sim_id, recipient.sim_id)
        self.revision = 0
        self.messages = []
        self.date_ready = False
        self.history_error = ""
        self.retry_turn, self.send_error = _failed_outgoing.get(self.request_key, (None, ""))
        self.retry_invitation = None
        self.page_ends = []
        self.older_end = 0
        self.shown_end = 0

    def current(self):
        return (current(self.actor, self.zone) and (self.from_hub or get_setting("phone_messages"))
                and current_branch(services) == self.branch
                and services.sim_info_manager().get(self.recipient.sim_id) is self.recipient)

    def render(self, result):
        if self.from_hub:
            show_hub_status(self.actor, "messages", "idle" if result else "error", self.visible)
        if not result:
            log("THREAD_ERROR", "Нет связи с сервисом переписки")
            self.history_error = "Нет связи с сервисом переписки [NET-01]."
            self.show_page(len(self.messages))
            return
        self.history_error = ""
        self.messages = result["messages"]
        self.date_ready = bool(result.get("date_ready"))
        self.page_ends = []
        self.show_page(len(self.messages))

    def show_page(self, end):
        from phase0_dialogue import sim_name
        from townwhisper_phone import message_time

        self.parts = []
        self.shown_end = end
        header = (self.key, self.scope["sim_id"], sim_name(self.recipient)[:42])
        flags = (int(self.date_ready), self.send_error or self.history_error)
        fields = []
        frame = encode_hud(HUD_DIALOGUE_PREFIX, "thread_v2", *header, "0", "0", *flags)
        start = end
        for index in range(end - 1, max(-1, end - 7), -1):
            row = self.messages[index]
            candidate = ["1" if row["outgoing"] else "0", row["body"],
                         message_time(row.get("sent_at"), include_day=True), row.get("status") or "",
                         row.get("card") or "", *fields]
            try:
                frame = encode_hud(HUD_DIALOGUE_PREFIX, "thread_v2", *header,
                                   int(index > 0), int(bool(self.page_ends)), *flags, *candidate)
            except ValueError:
                break
            start, fields = index, candidate
        self.older_end = start if start < end else 0

        def fallback():
            from phase0_dialogue import show_native_notice
            show_native_notice(self.actor, self.recipient, "Переписка Townwhisper", "Переписка не загрузилась [UI-01].")

        if start == end and end > 0:
            fallback()
        elif not send_widget_frame(self.actor, frame, self.visible, HUD_DIALOGUE_PREFIX, "hud-thread-received", fallback):
            fallback()

    def navigate(self, action):
        if action == "older" and self.older_end:
            self.page_ends.append(self.shown_end)
            self.show_page(self.older_end)
        elif action == "newer" and self.page_ends:
            self.show_page(self.page_ends.pop())

    def close(self):
        global _thread
        if _thread is self:
            _thread = None

    def visible(self):
        return _thread is self and self.current()

    def refresh(self, mark_seen=True):
        self.revision += 1
        revision = self.revision
        if self.from_hub:
            show_hub_status(self.actor, "messages", "loading", self.visible)
        from townwhisper_promise_ui import game_minute
        scope = dict(self.scope, messenger=True, game_minute=game_minute() if get_setting("invitations") else None)
        if not mark_seen:
            scope["mark_seen"] = False
        service_request(self.actor, "/v1/phone/thread", scope, self.token,
                        lambda: revision == self.revision and self.visible(), self.render)

    def choose_date_place(self):
        from phase0_dialogue import show_native_notice
        from townwhisper_invitation_ui import start_native_date
        from townwhisper_promise_ui import game_minute

        def notify(text):
            show_native_notice(self.actor, self.recipient, "Свидание Townwhisper", text)

        minute = game_minute()
        if not get_setting("invitations") or not self.date_ready or minute is None:
            log("DATE_PLACE_ERROR", "Выбор места сейчас недоступен [INV-05]")
            notify("Нет активного свидания или приглашения выключены [INV-05].")
            return
        self.date_ready = False
        notify("Запрашиваем выбор места.")

        def claimed(result):
            date = result.get("date") if result else None
            if not date:
                log("DATE_PLACE_ERROR", "Сервер не подтвердил свидание [INV-06]")
                notify("Свидание уже выбрано, истекло или сервер недоступен [INV-06].")
                self.refresh()
                return
            try:
                accepted = start_native_date(self.actor, self.recipient, date["place"])
            except (AttributeError, TypeError, ValueError, RuntimeError) as error:
                log("DATE_PLACE_ERROR", "Игра не открыла выбор места [INV-04]", repr(error))
                accepted = False
            if accepted:
                log("DATE_PLACE_QUEUED", "Штатный выбор места передан игре")
            else:
                log("DATE_PLACE_ERROR", "Игра отклонила выбор места [INV-04]")
                notify("Игра не открыла выбор места. Проверьте доступность сима [INV-04].")
            scope = {k: v for k, v in self.scope.items() if k != "sim_id"}
            payload = dict(scope, operation_id=date["operation_id"],
                           result="date_queued" if accepted else "date_unavailable")
            service_request(self.actor, "/v1/promises/receipt", payload, self.token, self.current, lambda _: None)

        service_request(self.actor, "/v1/promises/date/claim", dict(self.scope, game_minute=minute),
                        self.token, self.current, claimed)

    def event(self, state, message=""):
        if self.visible():
            frame = encode_hud(HUD_DIALOGUE_PREFIX, "thread_event", self.key, state, message)
            return send_widget_frame(self.actor, frame, self.visible, HUD_DIALOGUE_PREFIX)
        return False

    def send_failed(self, message):
        from phase0_dialogue import show_native_notice

        self.send_error = message
        log("SMS_FAILED", message, "sim_id=" + self.scope["sim_id"])
        if not self.event("error", message) and self.current():
            show_native_notice(self.actor, self.recipient, "Переписка · Townwhisper", message)

    def retry(self):
        if self.retry_invitation is not None:
            action = self.retry_invitation
            self.retry_invitation = None
            self.send_error = ""
            self.event("pending")
            action()
        elif self.retry_turn is not None:
            self.send(self.retry_turn["prompt"], retrying=True)
        else:
            self.refresh()

    def send(self, prompt, incoming=False, retrying=False):
        from phase0_dialogue import CHAT_TIMEOUT_SECONDS, dialogue_error, show_native_notice, sim_name, turn_payload

        now = monotonic()
        for key, expires in tuple(_inflight.items()):
            if expires <= now:
                _inflight.pop(key, None)
        if not self.current() or (not incoming and not self.visible()):
            if not incoming:
                self.send_failed("СМС не принято: сменился контакт или участок [SMS-01].")
            return False
        if self.request_key in _inflight:
            if not incoming:
                self.send_failed("Предыдущее сообщение ещё обрабатывается [SMS-05].")
            return False
        if retrying:
            turn = self.retry_turn
        else:
            self.retry_turn = None
            self.retry_invitation = None
            try:
                prompt = normalize_prompt(prompt)
            except ValueError:
                if not incoming:
                    self.send_failed("Введите сообщение от 1 до 500 символов [SMS-04].")
                return False
            try:
                profile = collect_context(self.actor, self.recipient, RelationshipTrack.FRIENDSHIP_TRACK,
                                          RelationshipTrack.ROMANCE_TRACK)
            except (AttributeError, TypeError, ValueError):
                if not incoming:
                    self.send_failed("Не удалось прочитать данные контакта [SMS-06].")
                return False
            if not incoming:
                from townwhisper_invitation_text import parse_invitation
                kind, when = parse_invitation(prompt, self.invitation_kind)
                if kind:
                    from townwhisper_invitation_ui import open_invitation

                    self.send_error = ""
                    log("SMS_ACCEPT", "Принято приглашение из переписки", "sim_id=" + self.scope["sim_id"])

                    def accepted():
                        self.retry_invitation = None
                        self.event("delivered")
                        if self.visible():
                            self.refresh()

                    def rejected(message, retry=None):
                        self.retry_invitation = retry or (lambda: self.send(prompt))
                        self.send_failed(message)

                    return open_invitation(self.actor, self.recipient, kind, when, message=prompt, channel="phone",
                                           on_result=accepted, on_error=rejected)
            turn = turn_payload(self.scope["sim_id"], prompt, actor_sim_id=self.scope["actor_sim_id"],
                            game_context=profile, branch_id=self.branch, scene_id=str(uuid4()), autonomous=incoming)
            turn["channel"] = "phone"
            language = get_setting("reply_language")
            if language in ("ru", "en"):
                turn["reply_language"] = language
            if incoming:
                turn["autonomy_limit"] = get_setting("autonomy_limit")
            if get_setting("story_notes"):
                turn["use_story"] = True
            if get_setting("promises"):
                from townwhisper_promise_ui import add_promise_context
                add_promise_context(turn)
            if not incoming:
                self.retry_turn = turn
        expires = now + CHAT_TIMEOUT_SECONDS
        _inflight[self.request_key] = expires

        def release():
            if _inflight.get(self.request_key) == expires:
                _inflight.pop(self.request_key)

        def valid():
            valid_now = _inflight.get(self.request_key) == expires and self.current()
            if not valid_now:
                release()
            return valid_now

        def finished(result, error=None):
            if _inflight.get(self.request_key) != expires:
                return
            release()
            if result and incoming:
                show_native_notice(self.actor, self.recipient, sim_name(self.recipient) + " · Сообщение", result["reply"])
            elif not incoming:
                visible = _thread if _thread and _thread.request_key == self.request_key and _thread.visible() else None
                target = visible or self
                detail = "sim_id={} operation={}".format(self.scope["sim_id"], turn["operation_id"])
                if result:
                    self.retry_turn = target.retry_turn = None
                    self.send_error = target.send_error = ""
                    log("SMS_REPLY", "Ответ сохранён в переписке", detail)
                    if visible is not None:
                        visible.refresh()
                    else:
                        log("SMS_REPLY_BACKGROUND", "Ответ сохранён при закрытом диалоге", detail)
                        show_native_notice(self.actor, self.recipient, sim_name(self.recipient) + " · Сообщение",
                                           "Получен ответ. Откройте переписку в телефоне.")
                else:
                    message = dialogue_error(error)
                    _failed_outgoing[self.request_key] = (turn, message)
                    if len(_failed_outgoing) > MAX_FAILED_THREADS:
                        _failed_outgoing.pop(next(iter(_failed_outgoing)))
                    target.retry_turn = turn
                    target.send_failed(message)

        if not incoming:
            _failed_outgoing.pop(self.request_key, None)
            self.send_error = ""
            log("SMS_ACCEPT", "СМС принято", "sim_id={} operation={}".format(self.scope["sim_id"], turn["operation_id"]))
            self.event("pending")
        service_request(self.actor, None, turn, self.token, valid, finished,
                        timeout=CHAT_TIMEOUT_SECONDS, transport=exchange, on_error=lambda error: finished(None, error))
        return True


def refresh_delivery(actor, branch, recipient_id):
    from townwhisper_phone import open_inbox
    open_inbox(actor, badge_only=True)
    if _thread and _thread.request_key == (branch, actor.sim_id, recipient_id) and _thread.visible():
        _thread.refresh(mark_seen=False)
        return True
    return False


def make_session(actor, recipient, from_hub=False, invitation_kind=None):
    from phase0_dialogue import read_local_token, valid_token

    branch, zone, token = current_branch(services), services.current_zone(), read_local_token()
    if branch is not None and zone is not None and valid_token(token):
        return PhoneSession(actor, recipient, token, zone, branch, from_hub, invitation_kind)
    return None


def open_thread(actor, recipient, from_hub=False, invitation_kind=None):
    global _thread
    from phase0_dialogue import show_reply

    _thread = make_session(actor, recipient, from_hub, invitation_kind)
    if _thread is None:
        log("THREAD_ERROR", "Нет сохранения или локального ключа [SMS-02]", "sim_id=" + str(recipient.sim_id))
        show_reply(actor, "Переписка · Townwhisper", "Откройте сохранённую игру с настроенным локальным сервером [SMS-02].")
        return False
    _thread.refresh()
    return True


def start_incoming(actor, recipient, text):
    from townwhisper_in_person import within_talking_distance

    a, b = actor.get_sim_instance(), recipient.get_sim_instance()
    if a is None or b is None or not within_talking_distance(a, b):
        return False
    session = make_session(actor, recipient, from_hub=True)
    return bool(session and session.send(text, incoming=True))


@sims4.commands.Command("townwhisper.phone_compose", command_type=sims4.commands.CommandType.Live)
def phone_compose(command: str = "", _connection=None):
    from phase0_dialogue import show_native_notice

    decoded = decode_compose_command(command)
    if decoded is None:
        log("COMPOSE_REJECT", "Команда СМС не прочитана", "format")
        return
    session, action, chunk, _ = decoded
    thread = _thread
    if thread is None or session != thread.key or not thread.visible():
        if action == "send":
            actor = services.active_sim_info()
            if actor is not None:
                show_native_notice(actor, actor, "Переписка · Townwhisper", "СМС не принято: открыт другой контакт или сменился участок [SMS-01].")
        return
    if action == "back":
        from townwhisper_phone import phone_home
        thread.close()
        phone_home("inbox")
        return
    if action == "retry":
        thread.retry()
        return
    if action == "dateplace":
        thread.choose_date_place()
        return
    if action in ("profile", "memory"):
        from townwhisper_profile import open_profile
        from townwhisper_memory_ui import open_memory_panel
        if action == "profile":
            open_profile(thread.actor, thread.recipient)
        else:
            open_memory_panel(thread.actor, thread.recipient, from_hub=True)
        return
    if action == "cancel":
        thread.close()
        return
    if action in ("older", "newer"):
        thread.navigate(action)
        return
    if action == "send":
        parts, thread.parts = thread.parts, []
        error = "Сообщение пришло не полностью. Попробуйте отправить его ещё раз."
        if chunk == str(len(parts)):
            try:
                prompt = bytes.fromhex("".join(parts)).decode("utf-16-be")
            except ValueError:
                prompt = None
            if prompt is not None:
                thread.send(prompt)
                return
        thread.send_failed(error + " [SMS-03].")
        return
    if (action == str(len(thread.parts)) and len(thread.parts) < 42 and 0 < len(chunk) <= 96
            and len(chunk) % 4 == 0 and all(char in "0123456789abcdef" for char in chunk)):
        thread.parts.append(chunk)
