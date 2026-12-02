import alarms
import clock
import services

from townwhisper_branch import current_branch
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


def poll_due(alarm):
    global _pending
    from phase0_dialogue import read_local_token, show_native_notice, sim_name, valid_token

    if alarm is not _alarm or services.current_zone() is not _zone or not get_setting("promises"):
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
        still_current = current(actor, zone) and get_setting("promises") and current_branch(services) == branch
        if not still_current and _pending == request_key:
            clear_pending()
        return still_current

    def deliver(result):
        clear_pending()
        promise = result.get("promise") if result else None
        if not promise:
            return
        recipient = services.sim_info_manager().get(int(promise["sim_id"]))
        outcome = "sim_unavailable"
        try:
            if recipient is not None and promise["kind"] == "phone_message":
                show_native_notice(actor, recipient, sim_name(recipient) + " · Сообщение", promise["message"])
                outcome = "message_shown"
            elif recipient is not None:
                message = promise.get("message") or (promise["subject"] + "\nВизит не состоялся.")
                show_native_notice(actor, recipient, sim_name(recipient) + " · Визит не состоялся", message)
                outcome = "visit_unavailable"
                _trace("promise-visit-fallback")
        except (AttributeError, TypeError, ValueError, RuntimeError):
            _trace("promise-notification-unavailable")
        service_request(actor, "/v1/promises/receipt",
                        dict(scope, operation_id=promise["operation_id"], result=outcome),
                        token, valid, lambda _: None)

    service_request(actor, "/v1/promises/due", dict(scope, game_minute=minute), token, valid, deliver)


def clear_pending():
    global _pending
    _pending = None
