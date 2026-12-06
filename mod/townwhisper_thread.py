from hashlib import sha256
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
from townwhisper_slice import adult_pair, player_text
from townwhisper_speech_wire import HUD_DIALOGUE_PREFIX, decode_compose_command, encode_hud

_thread = None
_inflight = {}
_pending_previews = {}
_failed_outgoing = {}
_page_offsets = {}
MAX_FAILED_THREADS = 16


def _load_draft(branch, actor_id, sim_id):
    try:
        from townwhisper_drafts import load_saved_draft
        return load_saved_draft(branch, actor_id, sim_id)
    except Exception:
        return ""


def _save_draft(branch, actor_id, sim_id, text):
    try:
        from townwhisper_drafts import save_draft_persistent
        return save_draft_persistent(branch, actor_id, sim_id, text)
    except Exception:
        return False


def _saved_drafts_for_actor(branch, actor_id):
    try:
        from townwhisper_drafts import saved_drafts_for_actor
        return saved_drafts_for_actor(branch, actor_id)
    except Exception:
        return {}


def unsynced_threads(branch, actor_id):
    """Keep the original contact reachable before its first server reply."""
    scope = branch, actor_id
    rows = {key[2]: (preview, "Ждём ответ") for key, preview in _pending_previews.items()
            if key[:2] == scope and _inflight.get(key, 0) > monotonic()}
    for key, (turn, _error, invitation) in _failed_outgoing.items():
        if key[:2] == scope and key[2] not in rows:
            rows[key[2]] = (turn["prompt"] if turn else "Приглашение", "Повторить")
    for sim_id, draft in _saved_drafts_for_actor(branch, actor_id).items():
        if sim_id not in rows:
            rows[sim_id] = (draft, "Черновик")
    return rows


class PhoneSession:
    def __init__(self, actor, recipient, token, zone, branch, from_hub=False, invitation_kind=None):
        self.actor, self.recipient, self.token, self.zone, self.branch = actor, recipient, token, zone, branch
        self.from_hub = from_hub
        self.invitation_kind = invitation_kind
        self.key = uuid4().hex
        self.parts = []
        self.draft_parts = []
        self.scope = {"branch_id": branch, "actor_sim_id": str(actor.sim_id), "sim_id": str(recipient.sim_id)}
        self.request_key = (branch, actor.sim_id, recipient.sim_id)
        self.disk_draft = _load_draft(branch, actor.sim_id, recipient.sim_id)
        self.view_key = sha256(":".join(map(str, self.request_key)).encode("ascii")).hexdigest()[:32]
        self.revision = 0
        self.messages = []
        self.date_ready = False
        self.meeting = None
        self.history_error = ""
        self.retry_turn, self.send_error, self.retry_invitation = _failed_outgoing.get(
            self.request_key, (None, "", None))
        self.loading_reply = False
        self.seen_cursor = ""
        self.receipted = ""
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
        for message in self.messages:
            effect = message.get("relationship_effect")
            if effect:
                self.apply_reply_relationship(dict(effect, operation_id=message["operation_id"]))
        if self.retry_turn and any(row.get("operation_id") == self.retry_turn["operation_id"] for row in self.messages):
            _failed_outgoing.pop(self.request_key, None)
            self.retry_turn = None
            self.send_error = ""
            if self.disk_draft:
                _save_draft(self.branch, self.actor.sim_id, self.recipient.sim_id, "")
                self.disk_draft = ""
        self.date_ready = bool(result.get("date_ready"))
        self.meeting = result.get("meeting")
        self.seen_cursor = result.get("seen_cursor") or ""
        self.loading_reply = False
        offsets = _page_offsets.get(self.request_key, ())
        self.page_ends = [len(self.messages) - offset for offset in offsets if offset < len(self.messages)]
        end = self.page_ends.pop() if self.page_ends else len(self.messages)
        self.show_page(end)
        if self.from_hub and self.date_ready and not self.adults():
            self.choose_date_place()

    def apply_reply_relationship(self, result):
        if current_branch(services) != self.branch:
            return
        has_world_cmd = isinstance(result.get("world_command"), dict)
        if not (result.get("friendship_delta") or result.get("romance_delta") or has_world_cmd or result.get("emotion")):
            return
        manager = services.sim_info_manager()
        actor, recipient = manager.get(self.actor.sim_id), manager.get(self.recipient.sim_id)
        if actor is None or recipient is None:
            return
        from phase0_dialogue import show_native_notice, sim_name
        from townwhisper_drafts import dispatch_sms_reply_effects
        import townwhisper_outcome as _outcome

        try:
            changes = dispatch_sms_reply_effects(actor, recipient, result, self.branch)
            last_fn = getattr(_outcome, "last_world_outcome", None)
            world_detail = last_fn() if last_fn is not None else None
            if world_detail is not None and self.current():
                if world_detail["status"] == "rejected":
                    show_native_notice(actor, recipient, "Townwhisper", "Не удалось позвать на участок [ACT-02].")
                elif world_detail["status"] == "queued":
                    show_native_notice(actor, recipient, "Townwhisper", "Приглашение группы поставлено в очередь.")
            if not changes or not any(changes):
                return
            labels = ("Дружба", "Романтика")
            detail = ", ".join("{} {:+.2g}".format(label, change)
                               for label, change in zip(labels, changes) if change)
            log("SMS_RELATIONSHIP_APPLIED", "Изменились отношения после переписки", detail)
            if self.current():
                show_native_notice(actor, recipient, sim_name(recipient), detail)
        except (AttributeError, KeyError, TypeError, ValueError, RuntimeError) as error:
            log("SMS_RELATIONSHIP_ERROR", "Не удалось изменить отношения после переписки", type(error).__name__)

    def show_page(self, end):
        from phase0_dialogue import sim_name
        from townwhisper_phone import message_time

        self.parts = []
        self.shown_end = end
        header = (self.key, self.scope["sim_id"], sim_name(self.recipient)[:42])
        pending = _inflight.get(self.request_key)
        phase = "pending" if pending is not None and pending > monotonic() else (
            "delivered" if self.loading_reply and not self.history_error else "")
        seen_cursor = self.seen_cursor if end == len(self.messages) else ""
        flags = (int(self.date_ready), phase, self.view_key, seen_cursor, player_text(self.send_error or self.history_error))
        kind = "thread_v3"
        if self.from_hub:
            from townwhisper_promise_ui import game_minute
            kind = "thread_v4"
            minute = game_minute()
            meeting = self.meeting or {}
            enabled = get_setting("invitations")
            state = meeting.get("state", "")
            offer = meeting.get("offered_minute")
            if state == "countered" and offer is not None and minute is not None and offer < minute:
                state = "expired"
            summary = meeting.get("summary", "") if meeting else ""
            flags += (str(minute % 1440 if minute is not None else -1), int(enabled),
                      int(enabled and self.adults()), meeting.get("id", ""), state,
                      summary[:110], int(bool(meeting.get("queued"))),
                      int(bool(meeting.get("started"))), player_text(meeting.get("result") or "")[:105])
        fields = []
        frame = encode_hud(HUD_DIALOGUE_PREFIX, kind, *header, "0", "0", *flags)
        start = end
        for index in range(end - 1, max(-1, end - 7), -1):
            row = self.messages[index]
            candidate = ["1" if row["outgoing"] else "0", row["body"],
                         message_time(row.get("sent_at"), include_day=True), row.get("status") or "",
                         row.get("card") or "", *fields]
            try:
                frame = encode_hud(HUD_DIALOGUE_PREFIX, kind, *header,
                                   int(index > 0), int(bool(self.page_ends)), *flags, *candidate)
            except ValueError:
                if fields:
                    break
                candidate[1] = row["body"].encode("utf-8")[:480].decode("utf-8", "ignore") + "…"
                frame = encode_hud(HUD_DIALOGUE_PREFIX, kind, *header,
                                   int(index > 0), int(bool(self.page_ends)), *flags, *candidate)
            start, fields = index, candidate
        self.older_end = start if start < end else 0

        def fallback():
            from phase0_dialogue import show_native_notice
            show_native_notice(self.actor, self.recipient, "Переписка Townwhisper", "Переписка не загрузилась [UI-01].")

        if start == end and end > 0:
            fallback()
        elif not send_widget_frame(self.actor, frame, self.visible, HUD_DIALOGUE_PREFIX, "hud-thread-received", fallback):
            fallback()
        elif self.disk_draft:
            draft_frame = encode_hud(HUD_DIALOGUE_PREFIX, "thread_draft", self.view_key, self.disk_draft[:420])
            send_widget_frame(self.actor, draft_frame, self.visible, HUD_DIALOGUE_PREFIX)

    def navigate(self, action):
        if action == "older" and self.older_end:
            self.page_ends.append(self.shown_end)
            self.show_page(self.older_end)
        elif action == "newer" and self.page_ends:
            self.show_page(self.page_ends.pop())
        else:
            return
        self.save_page_position()

    def save_page_position(self):
        if self.messages:
            _page_offsets[self.request_key] = tuple(len(self.messages) - end
                                                    for end in (*self.page_ends, self.shown_end))

    def close(self):
        global _thread
        if _thread is self:
            self.save_page_position()
            _thread = None

    def visible(self):
        return _thread is self and self.current()

    def refresh(self, mark_seen=True):
        self.revision += 1
        revision = self.revision
        if self.from_hub:
            show_hub_status(self.actor, "messages", "loading", self.visible)
        from townwhisper_promise_ui import game_minute
        scope = dict(self.scope, messenger=True, mark_seen=False, display_receipt=mark_seen,
                     include_operations=True,
                     game_minute=game_minute() if get_setting("invitations") else None)
        service_request(self.actor, "/v1/phone/thread", scope, self.token,
                        lambda: revision == self.revision and self.visible(), self.render)

    def mark_displayed(self, cursor):
        if not cursor or cursor != self.seen_cursor or cursor == self.receipted:
            return
        self.receipted = cursor

        def marked(result):
            if not result and self.receipted == cursor:
                self.receipted = ""

        service_request(self.actor, "/v1/phone/seen", dict(self.scope, seen_cursor=cursor),
                        self.token, self.current, marked)

    def ages(self):
        return {key: getattr(getattr(sim, "age", None), "name", None)
                for key, sim in (("actor_age", self.actor), ("recipient_age", self.recipient))}

    def adults(self):
        return adult_pair(*self.ages().values())

    def propose_meeting(self, spec):
        from townwhisper_invitation_ui import open_invitation
        from townwhisper_promise_ui import game_minute

        parts = spec.split(",")
        if len(parts) != 3 or parts[0] not in ("visit", "date") or parts[1] not in ("now", "today", "tomorrow"):
            return
        kind, day, hour = parts
        if not hour.isascii() or not hour.isdecimal() or len(hour) > 2 or int(hour) > 23:
            return
        if not get_setting("invitations") or self.request_key in _inflight:
            return
        minute = game_minute()
        if minute is None:
            self.send_failed("Игровое время пока недоступно.")
            return
        if kind == "date" and not self.adults():
            self.send_failed("На свидание могут пойти только молодые взрослые и старше.")
            return
        delay = 0 if day == "now" else int(hour) * 60 - minute % 1440 + 1440 * (day == "tomorrow")
        if delay < 0:
            self.send_failed("Это время уже прошло. Выберите другой час.")
            return
        self.submit_invitation(lambda accepted, rejected: open_invitation(
            self.actor, self.recipient, kind, delay, channel="phone",
            selected_place="home" if kind == "visit" else "current_lot", on_result=accepted, on_error=rejected))

    def meeting_action(self, action):
        from townwhisper_promise_ui import game_minute, request_due_now

        meeting = self.meeting or {}
        minute = game_minute()
        if not meeting.get("id") or minute is None or self.request_key in _inflight:
            return
        payload = dict(self.scope, operation_id=meeting["id"], action=action, game_minute=minute, **self.ages())

        def finish(result):
            if result:
                self.reply_saved()
                if action == "accept":
                    request_due_now()
            else:
                self.event("error", "Не удалось изменить план. Откройте переписку и проверьте состояние встречи.")
                self.refresh()

        service_request(self.actor, "/v1/invitations/transition", payload, self.token, self.current, finish)

    def choose_date_place(self):
        from phase0_dialogue import show_native_notice
        from townwhisper_invitation_ui import start_native_date
        from townwhisper_promise_ui import game_minute, request_promise_receipt

        def notify(text):
            show_native_notice(self.actor, self.recipient, "Свидание Townwhisper", text)

        minute = game_minute()
        if not get_setting("invitations") or not self.date_ready or minute is None:
            log("DATE_PLACE_ERROR", "Выбор места сейчас недоступен [INV-05]")
            notify("Нет активного свидания или приглашения выключены [INV-05].")
            return
        self.date_ready = False
        self.show_page(self.shown_end)
        notify("Запрашиваем выбор места.")

        def claimed(result):
            date = result.get("date") if result else None
            if not date:
                log("DATE_PLACE_ERROR", "Сервер не подтвердил свидание [INV-06]")
                notify("Свидание уже выбрано, истекло или сервер недоступен [INV-06].")
                self.refresh()
                return
            operation = date["operation_id"]
            receipt_scope = dict(branch_id=self.branch, actor_sim_id=self.scope["actor_sim_id"], operation_id=operation)

            def same_save():
                return current_branch(services) == self.branch

            def refresh_if_open(_result):
                if _thread and _thread.request_key == self.request_key and _thread.visible():
                    _thread.refresh(mark_seen=False)

            observation = None
            reason = None
            if date.get("structured") and self.adults():
                from townwhisper_invitation_ui import observe_date

                def stage(action):
                    payload = dict(receipt_scope, sim_id=self.scope["sim_id"], action=action,
                                   game_minute=game_minute() or minute)
                    service_request(self.actor, "/v1/invitations/transition", payload, self.token,
                                    same_save, refresh_if_open)

                def completed(outcome, started):
                    payload = dict(receipt_scope, result=outcome, game_queued=True, started=started)
                    request_promise_receipt(self.actor, payload, self.token, same_save, refresh_if_open)

                observation = observe_date(self.actor, self.recipient, self.branch, stage, completed)
                if observation is None:
                    reason = "observation_unavailable"

            try:
                accepted = reason is None and start_native_date(self.actor, self.recipient, date["place"])
                if not accepted and reason is None:
                    if not self.adults():
                        reason = "age"
                    elif self.recipient.is_dead:
                        reason = "guest_unavailable"
                    elif self.recipient.career_tracker.currently_at_work:
                        reason = "guest_busy"
                    elif date["place"] == "home" and self.actor.household.home_zone_id != self.zone.id:
                        reason = "host_away"
            except (AttributeError, TypeError, ValueError, RuntimeError) as error:
                log("DATE_PLACE_ERROR", "Игра не открыла выбор места [INV-04]", repr(error))
                accepted = False
            if not accepted and observation:
                observation.close()
            if accepted:
                log("DATE_PLACE_QUEUED", "Штатный выбор места передан игре", "operation=" + operation)
            else:
                log("DATE_PLACE_ERROR", "Игра отклонила выбор места [INV-04]")
                notify("Игра не открыла выбор места. Проверьте доступность сима [INV-04].")
            outcome = "date_queued" if accepted else "date_unavailable"
            payload = dict(receipt_scope, result=outcome)
            if accepted and date.get("structured"):
                payload["game_queued"] = True
            if reason:
                payload["reason"] = reason
            detail = "date {} operation={}".format(outcome, operation)

            def stored(status):
                if status is None:
                    log("INV_RECEIPT_ERROR", "Сервер не подтвердил итог [NET-02]", detail)
                    if self.current():
                        notify("Сервис не подтвердил запись итога [NET-02].")
                    return
                log("INV_RECEIPT_OK", "Итог передан в историю", detail)
                if _thread and _thread.request_key == self.request_key and _thread.visible():
                    _thread.refresh(mark_seen=False)

            request_promise_receipt(self.actor, payload, self.token,
                                    same_save, stored)

        service_request(self.actor, "/v1/promises/date/claim", dict(self.scope, game_minute=minute),
                        self.token, self.current, claimed)

    def event(self, state, message=""):
        if self.visible():
            frame = encode_hud(HUD_DIALOGUE_PREFIX, "thread_event", self.key, state, player_text(message))
            return send_widget_frame(self.actor, frame, self.visible, HUD_DIALOGUE_PREFIX)
        return False

    def send_failed(self, message):
        from phase0_dialogue import show_native_notice

        self.send_error = message
        log("SMS_FAILED", message, "sim_id=" + self.scope["sim_id"])
        if not self.event("error", message) and self.current():
            show_native_notice(self.actor, self.recipient, "Переписка · Townwhisper", message)

    def active_thread(self):
        if _thread and _thread.request_key == self.request_key and _thread.visible():
            return _thread
        return None

    def remember_failure(self, message, turn=None, invitation=None):
        _failed_outgoing[self.request_key] = (turn, message, invitation)
        if len(_failed_outgoing) > MAX_FAILED_THREADS:
            _failed_outgoing.pop(next(iter(_failed_outgoing)))
        target = self.active_thread() or self
        target.retry_turn = turn
        target.retry_invitation = invitation
        target.send_failed(message)

    def reply_saved(self):
        target = self.active_thread()
        if target is None:
            return False
        target.retry_turn = target.retry_invitation = None
        target.send_error = ""
        target.loading_reply = True
        target.event("delivered")
        target.refresh()
        return True

    def submit_invitation(self, submit, preview="Приглашение"):
        from phase0_dialogue import CHAT_TIMEOUT_SECONDS

        deadline = monotonic() + CHAT_TIMEOUT_SECONDS
        _inflight[self.request_key] = deadline
        _pending_previews[self.request_key] = preview
        _failed_outgoing.pop(self.request_key, None)
        self.send_error = ""
        self.event("pending")

        def finish():
            if _inflight.get(self.request_key) != deadline:
                return False
            _inflight.pop(self.request_key)
            _pending_previews.pop(self.request_key, None)
            return True

        def accepted():
            if finish():
                if current_branch(services) == self.branch and self.disk_draft:
                    _save_draft(self.branch, self.actor.sim_id, self.recipient.sim_id, "")
                    self.disk_draft = ""
                if not self.reply_saved() and self.current():
                    from phase0_dialogue import show_native_notice
                    show_native_notice(self.actor, self.recipient, "Переписка · Townwhisper",
                                       "Получен ответ на приглашение. Откройте переписку в телефоне.")

        def rejected(message, retry=None):
            if finish():
                self.remember_failure(message, invitation=retry)

        return submit(accepted, rejected)

    def retry(self):
        if _inflight.get(self.request_key, 0) > monotonic():
            self.event("pending")
            return
        if self.retry_invitation is not None:
            action = self.retry_invitation
            self.retry_invitation = None
            self.submit_invitation(lambda accepted, rejected: action(accepted, rejected, self))
        elif self.retry_turn is not None:
            self.send(self.retry_turn["prompt"], retrying=True)
        else:
            self.send_error = ""
            self.refresh()

    def send(self, prompt, incoming=False, retrying=False):
        from phase0_dialogue import CHAT_TIMEOUT_SECONDS, dialogue_error, show_native_notice, sim_name, turn_payload

        now = monotonic()
        for key, expires in tuple(_inflight.items()):
            if expires <= now:
                _inflight.pop(key, None)
                _pending_previews.pop(key, None)
        if not self.current() or (not incoming and not self.visible()):
            if not incoming:
                self.send_failed("Сообщение не принято: контакт или участок изменился.")
            return False
        if self.request_key in _inflight:
            if not incoming:
                self.event("pending")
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
                import townwhisper_invitation_text as _inv_text
                from townwhisper_promise_ui import game_minute
                minute = game_minute()
                if hasattr(_inv_text, "parse_invitation_with_companions"):
                    kind, when, companions = _inv_text.parse_invitation_with_companions(prompt, self.invitation_kind, minute)
                    if not kind and self.meeting and self.meeting["state"] == "needs_time":
                        kind, when, companions = _inv_text.parse_invitation_with_companions(
                            prompt, self.meeting["kind"], minute, default_day=self.meeting.get("time_hint") or "сегодня"
                        )
                else:
                    kind, when = _inv_text.parse_invitation(prompt, self.invitation_kind, minute)
                    companions = []
                    if not kind and self.meeting and self.meeting["state"] == "needs_time":
                        kind, when = _inv_text.parse_invitation(
                            prompt, self.meeting["kind"], minute, default_day=self.meeting.get("time_hint") or "сегодня"
                        )
                if kind:
                    from townwhisper_invitation_ui import open_invitation

                    log("SMS_ACCEPT", "Принято приглашение из переписки", "sim_id=" + self.scope["sim_id"])
                    extra_kw = {"companions": companions} if companions else {}
                    return self.submit_invitation(lambda accepted, rejected: open_invitation(
                        self.actor, self.recipient, kind, when, message=prompt, channel="phone",
                        selected_place="home" if kind == "visit" else "current_lot",
                        on_result=accepted, on_error=rejected, **extra_kw), preview=prompt)
            turn = turn_payload(self.scope["sim_id"], prompt, actor_sim_id=self.scope["actor_sim_id"],
                            game_context=profile, branch_id=self.branch, scene_id=str(uuid4()), autonomous=incoming)
            turn["channel"] = "phone"
            if not incoming:
                turn["phone_relationships"] = True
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
        if not incoming:
            _pending_previews[self.request_key] = turn["prompt"]

        def release():
            if _inflight.get(self.request_key) == expires:
                _inflight.pop(self.request_key)
                _pending_previews.pop(self.request_key, None)

        def valid():
            valid_now = _inflight.get(self.request_key) == expires
            if not valid_now:
                release()
            return valid_now

        def finished(result, error=None):
            if _inflight.get(self.request_key) != expires:
                return
            release()
            manager = services.sim_info_manager()
            same_context = (
                current_branch(services) == self.branch
                and manager.get(self.recipient.sim_id) is self.recipient
                and manager.get(self.actor.sim_id) in (self.actor, None)
            )
            if not same_context:
                return
            if incoming:
                target = self.active_thread()
                if target is not None:
                    target.refresh(mark_seen=bool(result))
                elif result and self.current():
                    show_native_notice(self.actor, self.recipient, sim_name(self.recipient) + " · Сообщение", result["reply"])
            else:
                detail = "sim_id={} operation={}".format(self.scope["sim_id"], turn["operation_id"])
                if result:
                    _save_draft(self.branch, self.actor.sim_id, self.recipient.sim_id, "")
                    self.disk_draft = ""
                    self.apply_reply_relationship(result)
                    log("SMS_REPLY", "Ответ сохранён в переписке", detail)
                    if not self.reply_saved() and self.current():
                        log("SMS_REPLY_BACKGROUND", "Ответ сохранён при закрытом диалоге", detail)
                        show_native_notice(self.actor, self.recipient, sim_name(self.recipient) + " · Сообщение",
                                           "Получен ответ. Откройте переписку в телефоне.")
                else:
                    self.remember_failure(dialogue_error(error), turn=turn)

        if not incoming:
            _failed_outgoing.pop(self.request_key, None)
            self.send_error = ""
            log("SMS_ACCEPT", "СМС принято", "sim_id={} operation={}".format(self.scope["sim_id"], turn["operation_id"]))
            self.event("pending")
        service_request(self.actor, None, turn, self.token, valid, finished,
                        timeout=CHAT_TIMEOUT_SECONDS, transport=exchange, on_error=lambda error: finished(None, error))
        return True


def close_thread():
    if _thread is not None:
        _thread.close()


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
    from townwhisper_profile import close_profile

    close_profile()
    close_thread()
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
    if action == "refresh":
        thread.refresh()
        return
    if action == "retry":
        thread.retry()
        return
    if action == "seen":
        thread.mark_displayed(chunk)
        return
    if action == "plan":
        thread.propose_meeting(chunk)
        return
    if action in ("acceptplan", "cancelplan"):
        thread.meeting_action("accept" if action == "acceptplan" else "cancel")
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
    if action == "dchunk":
        extra = decoded[3]
        if (chunk == str(len(thread.draft_parts)) and len(thread.draft_parts) < 42 and 0 < len(extra) <= 96
                and len(extra) % 4 == 0 and all(char in "0123456789abcdef" for char in extra)):
            thread.draft_parts.append(extra)
        return
    if action == "dsave":
        parts, thread.draft_parts = thread.draft_parts, []
        if chunk == str(len(parts)):
            try:
                draft_text = bytes.fromhex("".join(parts)).decode("utf-16-be") if parts else ""
            except ValueError:
                return
            _save_draft(thread.branch, thread.actor.sim_id, thread.recipient.sim_id, draft_text)
            thread.disk_draft = draft_text.strip()[:500]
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
