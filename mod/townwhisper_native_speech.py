from functools import wraps
from time import monotonic
from uuid import uuid4

import alarms
import clock
import sims4.commands
from distributor.ops import SendUIMessage
from distributor.system import Distributor
from zone import Zone

from townwhisper_branch import local_data_path
from townwhisper_diagnostics import log
from townwhisper_slice import dev_enabled
from townwhisper_speech_wire import EMOTIONS, HUD_DIALOGUE_PREFIX, HUD_PHONE_PREFIX, PREFIX, encode_frame, encode_hud


_ready = set()
_sending = None
_awaiting = None
_frames = []
_presentation_callbacks = {}
BATCH_SIZE = 96


def _trace(state):
    if not dev_enabled():
        return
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
    channels = {"ready": PREFIX, "hud-phone-ready": HUD_PHONE_PREFIX, "hud-dialogue-ready": HUD_DIALOGUE_PREFIX}
    if state in channels:
        prefix = channels[state]
        if prefix in _ready:
            return
        _ready.add(prefix)
    elif state == "unloaded":
        _ready.discard(PREFIX)
    elif state not in ("received", "rejected", "phone-received", "hud-phone-received",
                       "hud-composer-received", "hud-options-received", "hud-profile-received", "hud-thread-received", "hud-speech-queued",
                       "hud-speech-bound", "hud-wire-rejected", "hud-status-received", "hud-memory-received", "hud-confirm-received",
                       "hud-input-locked", "hud-input-released", "hud-inbox-received", "hud-appearance-received",
                       "hud-contact-grid-received", "hud-portrait-unavailable", "hud-player-speech-bound"):
        return
    _trace(state)
    messages = {
        "hud-dialogue-ready": "Интерфейс разговора подключён",
        "hud-phone-ready": "Интерфейс телефона подключён",
        "hud-phone-received": "Телефон показал контакты",
        "hud-options-received": "Телефон показал настройки",
        "hud-profile-received": "Телефон показал профиль",
        "hud-thread-received": "Телефон показал переписку",
        "hud-status-received": "Телефон показал состояние",
        "hud-memory-received": "Телефон показал память пары",
        "hud-input-locked": "Клавиши захвачены полем ввода",
        "hud-input-released": "Клавиши возвращены игре",
        "hud-inbox-received": "Показан список диалогов",
        "hud-contact-grid-received": "Показана сетка контактов",
        "hud-portrait-unavailable": "Ресурс портрета недоступен",
        "hud-player-speech-bound": "Реплика игрока привязана к активному симу",
        "hud-speech-bound": "Облачко привязано к симу",
        "hud-wire-rejected": "Интерфейс отклонил сообщение",
    }
    if state in messages:
        log(state.upper().replace("-", "_"), messages[state])
    if _awaiting is not None and state in (_awaiting[1], "hud-wire-rejected"):
        finish_ack(state == _awaiting[1])


def phone_ready():
    return HUD_PHONE_PREFIX in _ready and HUD_DIALOGUE_PREFIX in _ready


@sims4.commands.Command("townwhisper.speech_presented", command_type=sims4.commands.CommandType.Live)
def speech_presented(key: str = "", _connection=None):
    entry = _presentation_callbacks.pop(key, None)
    if entry is not None:
        expires, callback = entry
        if monotonic() < expires:
            callback()


def show_anchored_speech(owner, target, speaker, text, emotion, is_current, style="normal", fallback=None, *,
                         speaker_role="", continuation="", on_presented=None, bubble_style="paper"):
    if target is None:
        return False
    try:
        if HUD_DIALOGUE_PREFIX in _ready:
            fields = (target.id, speaker[:80], text[:400], emotion if emotion in EMOTIONS else "neutral", style)
            ticket = "p" + uuid4().hex if on_presented else ""
            styled = bubble_style in ("night", "contrast")
            if speaker_role or continuation or ticket or styled:
                fields += (speaker_role or "recipient", continuation)
            if ticket or styled:
                fields += (ticket,)
            if styled:
                fields += (bubble_style,)
            frame = encode_hud(HUD_DIALOGUE_PREFIX, "speech", *fields)
            queued = send_widget_frame(owner, frame, is_current, HUD_DIALOGUE_PREFIX, "hud-speech-queued", fallback)
            if queued and ticket:
                if len(_presentation_callbacks) >= 16:
                    _presentation_callbacks.pop(next(iter(_presentation_callbacks)))
                _presentation_callbacks[ticket] = (monotonic() + 90, on_presented)
            return queued
        if on_presented:
            return False
        frame = encode_frame(target.id, speaker, text, emotion)
    except (UnicodeError, ValueError):
        return False
    return send_widget_frame(owner, frame, is_current)


def show_hub_status(owner, tab, state, is_current):
    frame = encode_hud(HUD_DIALOGUE_PREFIX, "hub_state", tab, state)
    return send_widget_frame(owner, frame, is_current, HUD_DIALOGUE_PREFIX)


def show_game_composer(owner, session, speaker, is_current, fallback=None, invitation_kind=None, default_style="normal"):
    fields = [session, speaker[:80]]
    if invitation_kind or default_style != "normal":
        fields.extend((invitation_kind or "", default_style))
    frame = encode_hud(HUD_DIALOGUE_PREFIX, "compose", *fields)
    return send_widget_frame(owner, frame, is_current, HUD_DIALOGUE_PREFIX, "hud-composer-received", fallback)


def show_game_options(owner, session, settings, is_current, fallback=None):
    fields = [session]
    for key, value in settings.items():
        fields.extend((key, int(value) if type(value) is bool else value))
    frame = encode_hud(HUD_DIALOGUE_PREFIX, "settings", *fields)
    return send_widget_frame(owner, frame, is_current, HUD_DIALOGUE_PREFIX, "hud-options-received", fallback)


def compact_hud(value, limit):
    safe = value.replace("|", "｜").replace("%", "％").replace("\0", "�")
    return safe.encode("utf-8")[:limit].decode("utf-8", "ignore")


def show_game_profile(owner, key, sim_id, name, facts, relationships, is_current, fallback):
    fields = [key, sim_id, compact_hud(name, 100)]
    fields.extend(compact_hud(value, limit) for value, limit in zip(facts, (72, 132, 90, 144, 156)))
    for sim_id, label, friendship, romance, role in relationships:
        fields.extend((sim_id, compact_hud(label, 75), round(friendship), round(romance), role))
    frame = encode_hud(HUD_DIALOGUE_PREFIX, "profile_v5", *fields)
    return send_widget_frame(owner, frame, is_current, HUD_DIALOGUE_PREFIX, "hud-profile-received", fallback)


def show_game_confirmation(owner, key, title, recipient, is_current, fallback):
    frame = encode_hud(HUD_DIALOGUE_PREFIX, "confirm_erase", key, title, recipient[:80])
    return send_widget_frame(owner, frame, is_current, HUD_DIALOGUE_PREFIX, "hud-confirm-received", fallback)


def show_game_memory(owner, key, name, mode, page, has_more, profile_key, rows, is_current, fallback):
    fields = [key, compact_hud(name, 96), mode, page, int(has_more), int(bool(profile_key))]
    for channel, event, written, reply, note in rows:
        first, second = (note, "") if mode == "memory" and note else (written, reply)
        fields.extend((compact_hud(channel, 37), compact_hud(event, 71),
                       compact_hud(first, 99), compact_hud(second, 99)))
    frame = encode_hud(HUD_DIALOGUE_PREFIX, "journal", *fields)
    return send_widget_frame(owner, frame, is_current, HUD_DIALOGUE_PREFIX, "hud-memory-received", fallback)


def show_game_journal_detail(owner, key, name, row, is_current, fallback):
    fields = [key, compact_hud(name, 96)]
    fields.extend(compact_hud(value, limit) for value, limit in zip(row, (48, 140, 440, 620, 440)))
    frame = encode_hud(HUD_DIALOGUE_PREFIX, "journal_detail", *fields)
    return send_widget_frame(owner, frame, is_current, HUD_DIALOGUE_PREFIX, "hud-memory-received", fallback)


def send_widget_frame(owner, frame, is_current, prefix=PREFIX, ack=None, fallback=None):
    if not is_current():
        return False
    if prefix not in _ready:
        _trace("frame-widget-not-ready")
        return False
    if len(_frames) >= 8:
        return False
    _frames.append((owner, frame, is_current, prefix, ack, fallback))
    start_frame()
    return True


def start_frame():
    global _sending
    if _sending is not None or _awaiting is not None or not _frames:
        return
    owner, frame, is_current, prefix, ack, fallback = _frames.pop(0)
    cursor = 0

    def send_next(alarm):
        nonlocal cursor
        global _sending, _awaiting
        distributor = Distributor.instance()
        if prefix in _ready and is_current():
            end = min(cursor + BATCH_SIZE, len(frame))
            for event in frame[cursor:end]:
                distributor.add_op_with_no_owner(SendUIMessage(event))
            cursor = end
            if cursor < len(frame):
                return
            _trace("sent")
            if ack and fallback:
                timeout = alarms.add_alarm_real_time(
                    owner, clock.interval_in_real_seconds(2.5), expire_ack, cross_zone=True
                )
                _awaiting = (timeout, ack, is_current, fallback)
        elif fallback is not None and is_current():
            fallback()
        if _sending is not None:
            alarms.cancel_alarm(alarm)
            _sending = None
        start_frame()

    _sending = alarms.add_alarm_real_time(
        owner, clock.interval_in_real_seconds(.1), send_next, repeating=True, cross_zone=True
    )


def finish_ack(accepted):
    global _awaiting
    if _awaiting is None:
        return
    timeout, _, is_current, fallback = _awaiting
    _awaiting = None
    alarms.cancel_alarm(timeout)
    if not accepted and is_current():
        _trace("hud-fallback")
        fallback()
    start_frame()


def expire_ack(alarm):
    if _awaiting is not None and _awaiting[0] is alarm:
        finish_ack(False)


def _clear_at_zone_end(original):
    @wraps(original)
    def on_teardown(zone, client):
        global _sending, _awaiting
        _frames[:] = []
        _presentation_callbacks.clear()
        if _sending is not None:
            alarms.cancel_alarm(_sending)
            _sending = None
        if _awaiting is not None:
            alarms.cancel_alarm(_awaiting[0])
            _awaiting = None
        for prefix in _ready:
            Distributor.instance().add_op_with_no_owner(SendUIMessage(prefix + "Clear"))
        if "townwhisper_ingame_ui" in sys.modules:
            sys.modules["townwhisper_ingame_ui"].on_context_reset()
        if _ready:
            _trace("cleared")
        return original(zone, client)
    return on_teardown


Zone.on_teardown = _clear_at_zone_end(Zone.on_teardown)
