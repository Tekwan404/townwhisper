import queue
import sys
import threading
import time
import uuid
from html import escape

import alarms
import clock
import services
import sims4.commands
from distributor.shared_messages import IconInfoData
from relationships.relationship_track import RelationshipTrack
from sims4.localization import LocalizationHelperTuning
from ui.ui_dialog import UiDialogOk

from phase0_context import character_name, collect_context, collect_scene
from phase0_wire import HTTP_TIMEOUT_SECONDS, MAX_PROMPT_LENGTH, exchange, exchange_scene, normalize_prompt
from townwhisper_branch import current_branch, local_data_path
from townwhisper_in_person import nearby_speakers, start_conversation, try_speech_action, within_talking_distance
from townwhisper_native_speech import show_anchored_speech, show_game_composer
from townwhisper_settings import get_setting
from townwhisper_outcome import apply_outcome, are_adults


_pending = None
_chat_alarm = None
_chat_context = None
_composer = None
_route_alarm = None
_route_context = None
CHAT_TIMEOUT_SECONDS = HTTP_TIMEOUT_SECONDS + 3


def active_context():
    sim_info = services.active_sim_info()
    zone = services.current_zone()
    if sim_info is None or zone is None:
        raise ValueError("Load a household and select a Sim")
    return str(sim_info.sim_id), zone


def request_reply(exchange_request, payload, token, result):
    try:
        result.put(exchange_request(payload, token))
    except Exception as error:
        # No request contents, URL or token in the game log.
        result.put(type(error).__name__)


def request_async(exchange_request, payload, token):
    result = queue.Queue(maxsize=1)
    threading.Thread(target=request_reply, args=(exchange_request, payload, token, result), daemon=True).start()
    return result


def turn_payload(sim_id, prompt, actor_sim_id=None, game_context=None, previous_operation_id=None,
                 branch_id=None, style=None, scene_id=None, autonomous=False):
    payload = {
        "schema_version": 1,
        "operation_id": str(uuid.uuid4()),
        "sim_id": sim_id,
        "prompt": prompt,
    }
    if actor_sim_id is not None:
        payload["actor_sim_id"] = actor_sim_id
    if game_context is not None:
        payload["game_context"] = game_context
    if previous_operation_id is not None:
        payload["previous_operation_id"] = previous_operation_id
    if branch_id is not None:
        payload["branch_id"] = branch_id
    if style is not None:
        payload["speech_style"] = style
    if scene_id is not None:
        payload["scene_id"] = scene_id
    if autonomous:
        payload["autonomous"] = True
    return payload


def enqueue(sim_id, token, prompt):
    return request_async(exchange, turn_payload(sim_id, prompt), token)


def valid_token(token):
    return len(token) == 64 and all(ch in "0123456789abcdef" for ch in token)


def open_pie_chat(actor, recipient):
    return open_player_chat(actor, recipient, requires_instance=True)


def open_phone_chat(actor, recipient, description):
    return open_player_chat(actor, recipient, requires_instance=recipient.get_sim_instance() is not None,
                            description=description)


def read_local_token():
    path = local_data_path("local-token.txt")
    try:
        return path.read_text(encoding="ascii").strip() if path else ""
    except (OSError, UnicodeError):
        return ""


def open_player_chat(actor, recipient, requires_instance, description=None):
    zone = services.current_zone()
    active = services.active_sim_info()
    if zone is None or active is None or actor.sim_id != active.sim_id or actor.sim_id == recipient.sim_id:
        return False
    if requires_instance and recipient.get_sim_instance() is None:
        return False
    token = read_local_token()
    if not valid_token(token):
        show_reply(actor, "Townwhisper", "Настройте подключение к локальному сервису и попробуйте снова.")
        return False
    branch = current_branch(services)
    return show_chat(actor, recipient, zone, token, previous_branch=branch,
                     requires_instance=requires_instance, description=description)


def is_current_context(context):
    try:
        sim_id, zone = active_context()
    except ValueError:
        return False
    return (
        sim_id == context[0]
        and zone is context[1]
        and (context[2].get_sim_instance() is not None if context[3] else
             services.sim_info_manager().get(context[2].sim_id) is context[2])
    )


def sim_name(sim_info):
    return character_name(sim_info) or "Собеседник"


def localized(value):
    def localize(*_tokens):
        return LocalizationHelperTuning.get_raw_text(escape(value, quote=False))
    return localize


def show_reply(sim_info, title, body, portrait=None):
    dialog = UiDialogOk.TunableFactory().default(
        sim_info, title=localized(title), text=localized(body)
    )
    dialog.show_dialog(icon_override=IconInfoData(obj_instance=portrait or sim_info))


def clear_chat_alarm():
    global _chat_alarm, _chat_context
    if _chat_alarm is not None:
        alarms.cancel_alarm(_chat_alarm)
    _chat_alarm = None
    _chat_context = None


def send_chat(sim_info, context, token, prompt, previous_operation_id, style="normal", autonomous=False):
    global _chat_alarm, _chat_context
    recipient = context[2]
    listeners = [recipient]
    if not autonomous and context[3] and style in ("normal", "shout") and sim_info is not recipient:
        actor_sim, target_sim = sim_info.get_sim_instance(), recipient.get_sim_instance()
        if actor_sim is not None and target_sim is not None:
            listeners = nearby_speakers(actor_sim, target_sim, services.sim_info_manager().instanced_sims_gen())
    listeners_by_turn = []
    turns = []
    scene_id = str(uuid.uuid4())
    for listener in listeners:
        try:
            game_context = collect_context(
                sim_info, listener, RelationshipTrack.FRIENDSHIP_TRACK, RelationshipTrack.ROMANCE_TRACK
            )
        except (AttributeError, TypeError, ValueError):
            continue
        try:
            collect_scene(game_context, listener, [sim_info, *listeners])
        except (AttributeError, TypeError, ValueError):
            pass
        listener_context = (context[0], context[1], listener, context[3], context[4])
        earlier = previous_operation_id if listener is recipient else None
        turns.append(turn_payload(
            str(listener.sim_id), prompt, actor_sim_id=context[0], game_context=game_context,
            previous_operation_id=earlier, branch_id=context[4], style=style, scene_id=scene_id, autonomous=autonomous,
        ))
        if autonomous:
            turns[-1]["autonomy_limit"] = get_setting("autonomy_limit")
        if context[4] and get_setting("story_notes"):
            turns[-1]["use_story"] = True
        if context[4] and get_setting("promises"):
            from townwhisper_promise_ui import add_promise_context
            add_promise_context(turns[-1])
        listeners_by_turn.append(listener_context)
    if not turns:
        show_reply(sim_info, "Контекст сима недоступен", "Выберите другого сима и повторите попытку.")
        return False
    result = request_async(exchange_scene, turns, token) if len(turns) > 1 else request_async(exchange, turns[0], token)
    deadline = time.monotonic() + CHAT_TIMEOUT_SECONDS

    def check_reply(_alarm):
        if not is_current_context(context) or (context[4] and context[4] != current_branch(services)):
            clear_chat_alarm()
            return
        try:
            response = result.get_nowait()
        except queue.Empty:
            if time.monotonic() >= deadline:
                clear_chat_alarm()
                if not autonomous:
                    show_native_notice(sim_info, recipient, "Townwhisper", "Ответ задерживается.")
            return
        clear_chat_alarm()
        if isinstance(response, str):
            if not autonomous:
                show_native_notice(sim_info, recipient, "Townwhisper", "Ответ недоступен.")
            return
        replies = response if isinstance(response, list) else [response]
        for listener_context, response in zip(listeners_by_turn, replies):
            if is_current_context(listener_context):
                show_turn(sim_info, listener_context, response, style)

    _chat_alarm = alarms.add_alarm_real_time(
        sim_info, clock.interval_in_real_seconds(1), check_reply, repeating=True, cross_zone=False
    )
    _chat_context = context
    return True


def start_autonomous_chat(actor, recipient, opening):
    global _composer, _route_alarm, _route_context
    if _composer is not None and not is_current_context(_composer[2]):
        _composer = None
    if _route_alarm is not None and not is_current_context(_route_context):
        alarms.cancel_alarm(_route_alarm)
        _route_alarm = _route_context = None
    if _chat_alarm is not None or _route_alarm is not None or _composer is not None:
        return False
    zone = services.current_zone()
    actor_sim, target_sim = actor.get_sim_instance(), recipient.get_sim_instance()
    if zone is None or actor_sim is None or target_sim is None or not within_talking_distance(actor_sim, target_sim):
        return False
    token = read_local_token()
    if not valid_token(token):
        return False
    return send_chat(actor, (str(actor.sim_id), zone, recipient, True, current_branch(services)),
                     token, opening, None, autonomous=True)


def show_turn(sim_info, context, turn, style="normal"):
    _, _, recipient, _, branch_id = context
    title = sim_name(recipient)
    target = recipient.get_sim_instance()
    def can_present():
        return is_current_context(context) and (not context[3] or within_talking_distance(actor, target))

    actor = sim_info.get_sim_instance()
    if context[3]:
        if actor is None or target is None or not within_talking_distance(actor, target):
            show_native_notice(sim_info, recipient, "Townwhisper", "Собеседник уже отошёл.")
            return
    if context[3] and style not in ("thought", "whisper"):
        actions, weighted = get_setting("actions"), get_setting("weighted_outcomes")
        if actions:
            try_speech_action(turn.get("action"), target, actor)
        if actions or weighted:
            try:
                apply_outcome(sim_info, recipient, turn, weighted=weighted, branch=branch_id)
            except (AttributeError, TypeError, ValueError, RuntimeError):
                from townwhisper_native_speech import _trace
                _trace("outcome-api-unavailable")
    moods = {"joy": "Радость", "sadness": "Грусть", "anger": "Злость", "flirt": "Флирт",
             "embarrassment": "Смущение", "fear": "Страх", "boredom": "Скука", "surprise": "Удивление"}
    emotion = turn.get("emotion")
    if emotion == "flirt" and not are_adults(sim_info, recipient):
        emotion = "neutral"
    label = {"whisper": "Шёпот", "shout": "Крик", "thought": "Мысль"}.get(style) or moods.get(emotion)

    def fallback():
        show_native_notice(sim_info, recipient, title + (" · " + label if label else ""), turn["reply"])

    if not get_setting("bubbles") or not show_anchored_speech(
        sim_info, target, title, turn["reply"], emotion, can_present, style, fallback,
    ):
        fallback()


def show_native_notice(actor, recipient, title, text):
    from ui.ui_dialog_notification import UiDialogNotification

    notification = UiDialogNotification.TunableFactory().default(
        actor, title=localized(title), text=localized(text),
        auto_delete_reason=UiDialogNotification.UiDialogNotificationAutoDeleteReason.LEAVE_LIVE_MODE,
    )
    notification.show_dialog(icon_override=IconInfoData(obj_instance=recipient))


def test_native_speech(actor, recipient):
    zone = services.current_zone()
    sim = recipient.get_sim_instance()
    context = (str(actor.sim_id), zone, recipient, True, None)
    text = ("Привет! Это облачко Townwhisper. Поверни камеру и проверь, что реплика остаётся над симом. "
            "Эта длинная строка должна переноситься.")
    title = sim_name(recipient)

    def fallback():
        show_native_notice(actor, recipient, title + " · Радость", text)

    if not show_anchored_speech(actor, sim, title, text, "joy",
                                lambda: is_current_context(context), fallback=fallback):
        fallback()
    return True


@sims4.commands.Command("dialogueprobe.chat", command_type=sims4.commands.CommandType.Live)
def open_chat(token: str = "", target_id: str = "", _connection=None):
    output = sims4.commands.CheatOutput(_connection)
    if not valid_token(token):
        output("Expected a 64-character local token")
        return
    try:
        _, zone = active_context()
    except ValueError as error:
        output(str(error))
        return
    sim_info = services.active_sim_info()
    recipient = sim_info
    if target_id:
        if len(target_id) > 20 or not target_id.isascii() or not target_id.isdecimal():
            output("Expected a numeric Sim ID. Run dialogueprobe.sims")
            return
        recipient = services.sim_info_manager().get(int(target_id))
        if recipient is None or recipient.get_sim_instance() is None:
            output("Sim is not on the active lot. Run dialogueprobe.sims")
            return
    if not show_chat(sim_info, recipient, zone, token):
        output("A reply is already pending")


def show_chat(
    sim_info, recipient, zone, token, previous_operation_id=None,
    requires_instance=True, description=None, previous_branch=None
):
    global _composer, _route_alarm, _route_context
    if _route_alarm is not None:
        if is_current_context(_route_context):
            show_native_notice(sim_info, recipient, "Townwhisper", "Дождитесь, пока собеседник подойдёт.")
            return False
        alarms.cancel_alarm(_route_alarm)
        _route_alarm = _route_context = None
    if _chat_alarm is not None:
        if is_current_context(_chat_context):
            show_reply(sim_info, "Townwhisper", "Дождитесь ответа на предыдущую реплику.")
            return False
        clear_chat_alarm()

    branch_id = current_branch(services)
    if branch_id != previous_branch:
        previous_operation_id = None
    context = (str(sim_info.sim_id), zone, recipient, requires_instance, branch_id)
    session = uuid.uuid4().hex
    _composer = (session, sim_info, context, token, previous_operation_id, [])

    def current():
        return _composer is not None and _composer[0] == session and is_current_context(context)

    def fallback():
        fallback_composer(session, sim_info, recipient, description)

    if not show_game_composer(sim_info, session, sim_name(recipient), current, fallback):
        fallback()
    return True


def fallback_composer(session, actor, recipient, description):
    from sims4.collections import AttributeDict
    from ui.ui_dialog_generic import UiDialogTextInputOkCancel
    from ui.ui_text_input import UiTextInput, _TextInputLengthFixed

    length = _TextInputLengthFixed.TunableFactory(locked_args={"max_length": MAX_PROMPT_LENGTH}).default
    field = UiTextInput.TunableFactory(locked_args={"sort_order": 0, "length_restriction": length}).default
    dialog = UiDialogTextInputOkCancel.TunableFactory().default(
        actor, title=localized("Разговор с " + sim_name(recipient)), text=localized(description or "Что сказать?"),
        text_ok=localized("Отправить"), text_inputs=AttributeDict(message=field),
    )

    def submit(response):
        global _composer
        if _composer is None or session != _composer[0]:
            return
        _, owner, context, token, previous_id, _ = _composer
        _composer = None
        if response.accepted and is_current_context(context):
            submit_prompt(owner, context, token, previous_id, response.text_input_responses.get("message", ""), "normal")

    dialog.show_dialog(on_response=submit, icon_override=IconInfoData(obj_instance=recipient))


@sims4.commands.Command("townwhisper.compose", command_type=sims4.commands.CommandType.Live)
def compose_chunk(session: str = "", action: str = "", chunk: str = "", style: str = "normal", _connection=None):
    global _composer, _route_alarm, _route_context
    if _composer is None or session != _composer[0]:
        return
    _, actor, context, token, previous_operation_id, parts = _composer
    if not is_current_context(context) or action == "cancel":
        _composer = None
        return
    if action == str(len(parts)) and len(parts) < 42 and 0 < len(chunk) <= 96 and len(chunk) % 4 == 0:
        if all(char in "0123456789abcdef" for char in chunk):
            parts.append(chunk)
        return
    if action != "send":
        return
    _composer = None
    if chunk != str(len(parts)) or style not in ("normal", "whisper", "shout", "thought"):
        return
    try:
        prompt = bytes.fromhex("".join(parts)).decode("utf-16-be")
    except ValueError:
        show_native_notice(actor, context[2], "Townwhisper", "Не удалось прочитать реплику. Напиши её ещё раз.")
        return
    submit_prompt(actor, context, token, previous_operation_id, prompt, style)


def submit_prompt(actor, context, token, previous_operation_id, prompt, style):
    global _route_alarm, _route_context
    try:
        prompt = normalize_prompt(prompt)
    except ValueError:
        show_native_notice(actor, context[2], "Townwhisper", "Введите от 1 до 500 символов.")
        return
    active_branch = current_branch(services)
    previous_id = previous_operation_id if context[4] == active_branch else None
    context = (*context[:4], active_branch)
    recipient = context[2]
    if not context[3]:
        send_chat(actor, context, token, prompt, previous_id, style)
        return

    def arrive():
        global _route_alarm, _route_context
        _route_alarm = _route_context = None
        send_chat(actor, context, token, prompt, previous_id, style)

    def failed():
        global _route_alarm, _route_context
        _route_alarm = _route_context = None
        show_native_notice(actor, recipient, "Townwhisper", "Собеседник не смог подойти.")

    _route_context = context
    _route_alarm = start_conversation(actor, recipient, lambda: is_current_context(context), arrive, failed)
    if _route_alarm is None:
        failed()


@sims4.commands.Command("dialogueprobe.sims", command_type=sims4.commands.CommandType.Live)
def list_sims(_connection=None):
    output = sims4.commands.CheatOutput(_connection)
    try:
        active_id, _ = active_context()
    except ValueError as error:
        output(str(error))
        return
    sims = services.sim_info_manager().instanced_sims_gen()
    for sim in sorted(sims, key=lambda sim: sim_name(sim.sim_info).lower()):
        info = sim.sim_info
        sim_id = str(info.sim_id)
        suffix = " (active)" if sim_id == active_id else ""
        output("{}  {}{}".format(sim_id, sim_name(info), suffix))


@sims4.commands.Command("dialogueprobe.info", command_type=sims4.commands.CommandType.Live)
def show_info(_connection=None):
    output = sims4.commands.CheatOutput(_connection)
    output("Dialogue probe loaded. Python: " + sys.version.split()[0])
    try:
        sim_id, _ = active_context()
        output("Active Sim ID: " + sim_id)
    except ValueError as error:
        output(str(error))


@sims4.commands.Command("dialogueprobe.start", command_type=sims4.commands.CommandType.Live)
def start_probe(token: str = "", _connection=None):
    global _pending
    output = sims4.commands.CheatOutput(_connection)
    if _pending is not None:
        output("Run dialogueprobe.poll for the pending request")
        return
    if not valid_token(token):
        output("Expected a disposable 64-character local token")
        return
    try:
        sim_id, zone = active_context()
    except ValueError as error:
        output(str(error))
        return

    _pending = (sim_id, zone, enqueue(sim_id, token, "Say hello in one sentence."))
    output("Request queued. Run dialogueprobe.poll")


@sims4.commands.Command("dialogueprobe.poll", command_type=sims4.commands.CommandType.Live)
def poll_probe(_connection=None):
    global _pending
    output = sims4.commands.CheatOutput(_connection)
    if _pending is None:
        output("No pending request")
        return
    sim_id, zone, result = _pending
    try:
        response = result.get_nowait()
    except queue.Empty:
        output("Still waiting")
        return

    _pending = None
    try:
        current_sim_id, current_zone = active_context()
    except ValueError:
        output("Active context changed, reply discarded")
        return
    if current_sim_id != sim_id or current_zone is not zone:
        output("Active context changed, reply discarded")
    elif isinstance(response, str):
        output("Probe failed: " + response)
    else:
        output("{} [{}] {}".format(response["operation_id"], response["source"], response["reply"]))
