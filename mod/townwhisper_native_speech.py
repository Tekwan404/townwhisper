from functools import wraps

import alarms
import clock
import sims4.commands
from distributor.ops import SendUIMessage
from distributor.system import Distributor
from zone import Zone

from townwhisper_branch import local_data_path
from townwhisper_speech_wire import HUD_PHONE_PREFIX, PREFIX, encode_frame


_ready = set()
_sending = None
BATCH_SIZE = 96


def _trace(state):
    path = local_data_path("native-speech.trace")
    if path is not None:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="ascii") as trace:
                trace.write(state + "\n")
        except OSError:
            pass


@sims4.commands.Command("townwhisper.speech_status", command_type=sims4.commands.CommandType.Live)
def widget_status(state: str = "", _connection=None):
    if state in ("ready", "hud-phone-ready"):
        prefix = PREFIX if state == "ready" else HUD_PHONE_PREFIX
        if prefix in _ready:
            return
        _ready.add(prefix)
    elif state == "unloaded":
        _ready.discard(PREFIX)
    elif state not in ("received", "rejected", "phone-received", "hud-phone-received"):
        return
    _trace(state)


def show_anchored_speech(owner, target, speaker, text, emotion, is_current):
    if target is None:
        return False
    try:
        frame = encode_frame(target.id, speaker, text, emotion)
    except (UnicodeError, ValueError):
        return False
    return send_widget_frame(owner, frame, is_current)


def send_widget_frame(owner, frame, is_current, prefix=PREFIX):
    global _sending
    if not is_current():
        return False
    if prefix not in _ready:
        _trace("frame-widget-not-ready")
        return False
    if _sending is not None:
        alarms.cancel_alarm(_sending)
    cursor = 0

    def send_next(alarm):
        nonlocal cursor
        global _sending
        distributor = Distributor.instance()
        if prefix not in _ready or not is_current():
            distributor.add_op_with_no_owner(SendUIMessage(prefix + "Clear"))
            alarms.cancel_alarm(alarm)
            _sending = None
            return
        end = min(cursor + BATCH_SIZE, len(frame))
        for event in frame[cursor:end]:
            distributor.add_op_with_no_owner(SendUIMessage(event))
        cursor = end
        if cursor == len(frame):
            alarms.cancel_alarm(alarm)
            _sending = None
            _trace("sent")

    _sending = alarms.add_alarm_real_time(
        owner, clock.interval_in_real_seconds(.1), send_next, repeating=True, cross_zone=True
    )
    return True


def _clear_at_zone_end(original):
    @wraps(original)
    def on_teardown(zone, client):
        global _sending
        if _sending is not None:
            alarms.cancel_alarm(_sending)
            _sending = None
        for prefix in _ready:
            Distributor.instance().add_op_with_no_owner(SendUIMessage(prefix + "Clear"))
        if _ready:
            _trace("cleared")
        return original(zone, client)
    return on_teardown


Zone.on_teardown = _clear_at_zone_end(Zone.on_teardown)
