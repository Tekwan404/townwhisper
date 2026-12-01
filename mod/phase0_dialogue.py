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
from sims4.collections import AttributeDict
from sims4.localization import LocalizationHelperTuning
from ui.ui_dialog import UiDialogOk
from ui.ui_dialog_generic import UiDialogTextInputOkCancel
from ui.ui_text_input import UiTextInput, _TextInputLengthFixed

from phase0_context import character_name, collect_context
from phase0_wire import HTTP_TIMEOUT_SECONDS, MAX_PROMPT_LENGTH, exchange, normalize_prompt
from townwhisper_branch import current_branch, local_data_path
from townwhisper_native_speech import show_anchored_speech


_pending = None
_chat_alarm = None
_chat_context = None
_last_native_turn = None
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


def enqueue(sim_id, token, prompt, actor_sim_id=None, game_context=None, previous_operation_id=None, branch_id=None):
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
    return request_async(exchange, payload, token)


def valid_token(token):
    return len(token) == 64 and all(ch in "0123456789abcdef" for ch in token)


def open_pie_chat(actor, recipient):
    return open_player_chat(actor, recipient, requires_instance=True)


def open_phone_chat(actor, recipient, description):
    return open_player_chat(actor, recipient, requires_instance=False, description=description)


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
    scope = (actor.sim_id, recipient.sim_id, zone, branch)
    previous_id = _last_native_turn[1] if _last_native_turn and _last_native_turn[0] == scope else None
    return show_chat(actor, recipient, zone, token, previous_operation_id=previous_id, previous_branch=branch,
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


def send_chat(sim_info, context, token, prompt, previous_operation_id):
    global _chat_alarm, _chat_context
    recipient = context[2]
    try:
        game_context = collect_context(
            sim_info, recipient, RelationshipTrack.FRIENDSHIP_TRACK, RelationshipTrack.ROMANCE_TRACK
        )
    except (AttributeError, TypeError, ValueError):
        show_reply(sim_info, "Контекст сима недоступен", "Выберите другого сима и повторите попытку.")
        return
    result = enqueue(
        str(recipient.sim_id), token, prompt, actor_sim_id=context[0],
        game_context=game_context, previous_operation_id=previous_operation_id, branch_id=context[4]
    )
    deadline = time.monotonic() + CHAT_TIMEOUT_SECONDS

    def check_reply(_alarm):
        if not is_current_context(context):
            clear_chat_alarm()
            return
        try:
            response = result.get_nowait()
        except queue.Empty:
            if time.monotonic() >= deadline:
                clear_chat_alarm()
                show_reply(sim_info, "Ответ задерживается", "Попробуйте отправить реплику ещё раз.")
            return
        clear_chat_alarm()
        if isinstance(response, str):
            show_reply(sim_info, "Ответ недоступен", "Проверьте локальный сервер и повторите попытку.")
            return
        show_turn(sim_info, context, response)

    _chat_alarm = alarms.add_alarm_real_time(
        sim_info, clock.interval_in_real_seconds(1), check_reply, repeating=True, cross_zone=False
    )
    _chat_context = context


def show_turn(sim_info, context, turn):
    global _last_native_turn
    _, zone, recipient, _, branch_id = context
    title = sim_name(recipient)
    _last_native_turn = ((sim_info.sim_id, recipient.sim_id, zone, branch_id), turn["operation_id"])
    if show_anchored_speech(sim_info, recipient.get_sim_instance(), title, turn["reply"],
                            turn.get("emotion"), lambda: is_current_context(context)):
        return
    show_native_notice(sim_info, recipient, title, turn["reply"])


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
    if show_anchored_speech(actor, sim, sim_name(recipient), text, "joy", lambda: is_current_context(context)):
        return True
    show_native_notice(actor, recipient, "Проверка Townwhisper", "Игровой виджет ещё не подтвердил загрузку.")
    return False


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
    if _chat_alarm is not None:
        if is_current_context(_chat_context):
            show_reply(sim_info, "Townwhisper", "Дождитесь ответа на предыдущую реплику.")
            return False
        clear_chat_alarm()

    branch_id = current_branch(services)
    if branch_id != previous_branch:
        previous_operation_id = None
    context = (str(sim_info.sim_id), zone, recipient, requires_instance, branch_id)
    input_hint = "До {} символов.".format(MAX_PROMPT_LENGTH)
    if description:
        input_hint = "{}\n{}".format(description, input_hint)
    # The stock text box otherwise truncates input to 20 characters.
    length = _TextInputLengthFixed.TunableFactory(
        locked_args={"max_length": MAX_PROMPT_LENGTH}
    ).default
    field = UiTextInput.TunableFactory(
        locked_args={"sort_order": 0, "length_restriction": length}
    ).default
    dialog = UiDialogTextInputOkCancel.TunableFactory().default(
        sim_info,
        title=localized(sim_name(recipient)),
        text=localized(input_hint),
        text_ok=localized("Отправить"),
        text_inputs=AttributeDict(message=field),
    )

    def on_submit(response):
        if not response.accepted or _chat_alarm is not None or not is_current_context(context):
            return
        try:
            prompt = normalize_prompt(response.text_input_responses.get("message", ""))
        except ValueError:
            show_reply(sim_info, "Проверьте реплику", "Введите от 1 до {} символов.".format(MAX_PROMPT_LENGTH))
            return
        active_branch = current_branch(services)
        send_chat(
            sim_info, (*context[:4], active_branch), token, prompt,
            previous_operation_id if active_branch == branch_id else None,
        )

    dialog.show_dialog(on_response=on_submit, icon_override=IconInfoData(obj_instance=recipient))
    return True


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
