import alarms
import clock
import services

from townwhisper_branch import current_branch
from townwhisper_diagnostics import log
from townwhisper_forms import service_request
from townwhisper_native_speech import _trace
from townwhisper_settings import get_setting

_alarm = None
_zone = None
_pending = None


def game_minute():
    try:
        return int(services.game_clock_service().now().absolute_minutes())
    except (AttributeError, TypeError, ValueError):
        return None


def add_promise_context(turn):
    if _alarm is None or services.current_zone() is not _zone:
        return
    minute = game_minute()
    if minute is None:
        _trace("promise-clock-unavailable")
    elif turn.get("speech_style") not in ("thought", "whisper") and not turn.get("autonomous"):
        turn.update(game_minute=minute, allow_plans=True)


def install_promise_alarm(zone):
    global _alarm, _zone
    if zone is None or (_zone is zone and _alarm is not None):
        return
    try:
        _alarm = alarms.add_alarm(zone, clock.interval_in_sim_minutes(5), poll_due, repeating=True)
    except (AttributeError, TypeError, RuntimeError):
        _alarm = None
    _zone = zone
    if _alarm is None:
        _trace("promise-alarm-unavailable")


def ensure_scheduler(zone):
    install_promise_alarm(zone)
    return _alarm is not None and _zone is zone


def request_due_now():
    if _alarm is not None:
        poll_due(_alarm)


def polling_enabled():
    return get_setting("promises") or get_setting("invitations")


def request_promise_receipt(actor, payload, token, valid, on_status):
    payload = dict(payload, confirm=True)

    def post(can_retry):
        def stored(result):
            status = result.get("status") if result else None
            if status is None and can_retry:
                post(False)
            else:
                on_status(status)

        service_request(actor, "/v1/promises/receipt", payload, token, valid, stored)

    post(True)


def poll_due(alarm):
    global _pending
    from phase0_dialogue import read_local_token, show_native_notice, sim_name, valid_token

    if alarm is not _alarm or services.current_zone() is not _zone or not polling_enabled():
        return
    actor = services.active_sim_info()
    zone, minute, branch = _zone, game_minute(), current_branch(services)
    if actor is None or branch is None or minute is None:
        return
    request_key = (zone, branch, actor.sim_id)
    if _pending is not None and _pending[:2] == request_key[:2]:
        return
    token = read_local_token()
    if not valid_token(token):
        return
    scope = {"branch_id": branch, "actor_sim_id": str(actor.sim_id)}
    _pending = request_key

    def release():
        global _pending
        if _pending is request_key:
            _pending = None

    def valid():
        still_current = _pending is request_key and services.current_zone() is zone and current_branch(services) == branch
        if not still_current:
            release()
        return still_current

    def deliver(result):
        promise = result.get("promise") if result else None
        if not promise:
            release()
            return
        recipient_id = int(promise["sim_id"])
        recipient = services.sim_info_manager().get(recipient_id)
        kind, operation = promise["kind"], promise["operation_id"]
        home_visit = kind == "visit" and promise.get("place") == "home"
        if not home_visit and services.active_sim_info() is not actor:
            release()
            return
        outcome_received = False

        def complete(outcome, reason=None):
            nonlocal outcome_received
            if outcome_received or not valid():
                return
            outcome_received = True
            detail = "{} {} operation={}{}".format(kind, outcome, operation, " reason=" + reason if reason else "")
            log("INV_DELIVERY" if kind != "phone_message" else "PROMISE_DELIVERY", "Получен итог договорённости", detail)
            if recipient is not None and not home_visit and outcome in ("message_shown", "visit_unavailable", "date_unavailable"):
                message = promise.get("message") or "Извини, встречу придётся перенести."
                if outcome == "date_unavailable":
                    message = "Не удалось запустить свидание в игре [INV-04]."
                try:
                    show_native_notice(actor, recipient, sim_name(recipient) + " · Townwhisper", message)
                except (AttributeError, TypeError, ValueError, RuntimeError):
                    if outcome == "message_shown":
                        outcome = "sim_unavailable"
                    _trace("promise-notification-unavailable")

            payload = dict(scope, operation_id=operation, result=outcome)
            if reason:
                payload["reason"] = reason
            if promise.get("structured"):
                payload["game_queued"] = queued
                payload["started"] = started
            if (home_visit and outcome == "arrived" and get_setting("autonomy")
                    and get_setting("phone_messages") and get_setting("phone_initiative")):
                payload["visit_sms_limit"] = get_setting("autonomy_limit")

            def stored(status):
                release()
                if status is None:
                    log("INV_RECEIPT_ERROR", "Сервер не подтвердил итог [NET-02]", detail)
                    if home_visit and recipient is not None and services.active_sim_info() is actor:
                        show_native_notice(actor, recipient, "Townwhisper", "Не удалось записать итог визита [NET-02].")
                    return
                log("INV_RECEIPT_OK", "Итог передан в историю", detail)
                if home_visit and services.active_sim_info() is actor:
                    from townwhisper_thread import refresh_delivery
                    if not refresh_delivery(actor, branch, recipient_id) and recipient is not None:
                        message = ("Сим уже на участке. Итог в переписке." if status == "fulfilled"
                                   else "В переписке есть итог приглашения.")
                        show_native_notice(actor, recipient, sim_name(recipient) + " · Townwhisper", message)

            request_promise_receipt(actor, payload, token, valid, stored)

        queued = False
        started = False

        def record_stage(stage):
            nonlocal queued, started
            if stage == "game_queued":
                queued = True
            else:
                started = True
            payload = dict(scope, sim_id=str(recipient_id), operation_id=operation,
                           action=stage, game_minute=game_minute() or minute)

            def saved(result):
                if result and services.active_sim_info() is actor and valid():
                    from townwhisper_thread import refresh_delivery
                    refresh_delivery(actor, branch, recipient_id)

            service_request(actor, "/v1/invitations/transition", payload, token, valid, saved)

        if recipient is None:
            complete("sim_unavailable")
        elif kind == "phone_message":
            complete("message_shown")
        elif kind == "date":
            # The known date route requires the game's venue picker. Keep delivery non-modal.
            complete("date_unavailable")
        else:
            if home_visit and get_setting("invitations"):
                try:
                    from townwhisper_invitation_ui import observe_home_visit
                    companions = promise.get("companions") or ()
                    if promise.get("structured"):
                        observe_home_visit(actor, recipient, valid, complete, on_stage=record_stage, companions=companions)
                    else:
                        observe_home_visit(actor, recipient, valid, complete, companions=companions)
                    return
                except (ImportError, AttributeError, TypeError, ValueError, RuntimeError):
                    _trace("invitation-visit-engine-unavailable")
            complete("visit_unavailable", "game_rejected" if home_visit else None)

    service_request(actor, "/v1/promises/due",
                    dict(scope, game_minute=minute, invitations=get_setting("invitations"),
                         legacy=get_setting("promises"), include_dates=False), token, valid, deliver)
