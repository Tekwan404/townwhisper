import alarms
import clock
import services

from townwhisper_branch import current_branch
from townwhisper_diagnostics import log
from townwhisper_forms import service_request
from townwhisper_native_speech import _trace
from townwhisper_settings import current, get_setting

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
    if zone is None or _zone is zone:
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
    if _pending == request_key:
        return
    token = read_local_token()
    if not valid_token(token):
        return
    scope = {"branch_id": branch, "actor_sim_id": str(actor.sim_id)}
    _pending = request_key

    def valid():
        still_current = current(actor, zone) and polling_enabled() and current_branch(services) == branch
        if not still_current and _pending == request_key:
            clear_pending()
        return still_current

    def deliver(result):
        promise = result.get("promise") if result else None
        if not promise:
            clear_pending()
            return
        recipient = services.sim_info_manager().get(int(promise["sim_id"]))
        kind = promise["kind"]

        def complete(outcome):
            clear_pending()
            if not valid():
                return
            log("INV_DELIVERY" if kind != "phone_message" else "PROMISE_DELIVERY",
                {"arrived": "Сим пришёл", "visit_unavailable": "Сим не смог прийти",
                 "date_unavailable": "Свидание не запустилось", "sim_unavailable": "Сим недоступен",
                 "message_shown": "Сообщение доставлено"}.get(outcome, "План передан игре"),
                kind + " " + outcome)
            if recipient is not None:
                if outcome in ("message_shown", "visit_unavailable", "date_unavailable"):
                    message = promise.get("message") or "Извини, встречу придётся перенести."
                    if outcome == "date_unavailable":
                        message = "Не удалось запустить свидание в игре [INV-04]."
                    try:
                        show_native_notice(actor, recipient, sim_name(recipient) + " · Townwhisper", message)
                    except (AttributeError, TypeError, ValueError, RuntimeError):
                        if outcome == "message_shown":
                            outcome = "sim_unavailable"
                        _trace("promise-notification-unavailable")
                elif outcome == "arrived":
                    try:
                        show_native_notice(actor, recipient, "Townwhisper", sim_name(recipient) + " уже на участке.")
                    except (AttributeError, TypeError, ValueError, RuntimeError):
                        _trace("invitation-arrival-notification-unavailable")
            service_request(actor, "/v1/promises/receipt",
                            dict(scope, operation_id=promise["operation_id"], result=outcome),
                            token, valid, lambda _: None)

        if recipient is None:
            complete("sim_unavailable")
        elif kind == "phone_message":
            complete("message_shown")
        elif kind == "date":
            # The known date route requires the game's venue picker. Keep delivery non-modal.
            complete("date_unavailable")
        else:
            if promise.get("place") == "home" and get_setting("invitations"):
                try:
                    from townwhisper_invitation_ui import observe_home_visit
                    if observe_home_visit(actor, recipient, valid, complete):
                        return
                except (ImportError, AttributeError, TypeError, ValueError, RuntimeError):
                    _trace("invitation-visit-engine-unavailable")
            _trace("promise-visit-fallback")
            complete("visit_unavailable")

    service_request(actor, "/v1/promises/due",
                    dict(scope, game_minute=minute, invitations=get_setting("invitations"),
                         legacy=get_setting("promises"), include_dates=False), token, valid, deliver)


def clear_pending():
    global _pending
    _pending = None
