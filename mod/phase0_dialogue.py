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
from sims4.collections import AttributeDict
from sims4.localization import LocalizationHelperTuning
from ui.ui_dialog import UiDialogOk
from ui.ui_dialog_generic import UiDialogTextInputOkCancel
from ui.ui_text_input import UiTextInput, _TextInputLengthFixed

from phase0_wire import MAX_PROMPT_LENGTH, exchange, normalize_prompt


_pending = None
_chat_alarm = None
_chat_context = None
CHAT_TIMEOUT_SECONDS = 12


def active_context():
    sim_info = services.active_sim_info()
    zone = services.current_zone()
    if sim_info is None or zone is None:
        raise ValueError("Load a household and select a Sim")
    return str(sim_info.sim_id), zone


def request_reply(payload, token, result):
    try:
        result.put(exchange(payload, token))
    except Exception as error:
        # No request contents, URL or token in the game log.
        result.put(type(error).__name__)


def enqueue(sim_id, token, prompt):
    payload = {
        "schema_version": 1,
        "operation_id": str(uuid.uuid4()),
        "sim_id": sim_id,
        "prompt": prompt,
    }
    result = queue.Queue(maxsize=1)
    threading.Thread(target=request_reply, args=(payload, token, result), daemon=True).start()
    return result


def valid_token(token):
    return len(token) == 64 and all(ch in "0123456789abcdef" for ch in token)


def is_current_context(context):
    try:
        sim_id, zone = active_context()
    except ValueError:
        return False
    return sim_id == context[0] and zone is context[1]


def localized(value):
    def localize(*_tokens):
        return LocalizationHelperTuning.get_raw_text(escape(value, quote=False))
    return localize


def show_reply(sim_info, title, body):
    dialog = UiDialogOk.TunableFactory().default(
        sim_info, title=localized(title), text=localized(body)
    )
    dialog.show_dialog(icon_override=IconInfoData(obj_instance=sim_info))


def clear_chat_alarm():
    global _chat_alarm, _chat_context
    if _chat_alarm is not None:
        alarms.cancel_alarm(_chat_alarm)
    _chat_alarm = None
    _chat_context = None


def send_chat(sim_info, context, token, prompt):
    global _chat_alarm, _chat_context
    result = enqueue(context[0], token, prompt)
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
        title = (sim_info.full_name.strip() or "Ответ") if response["source"] == "model" else "Проверка связи"
        show_reply(sim_info, title, response["reply"])

    _chat_alarm = alarms.add_alarm_real_time(
        sim_info, clock.interval_in_real_seconds(1), check_reply, repeating=True, cross_zone=False
    )
    _chat_context = context


@sims4.commands.Command("dialogueprobe.chat", command_type=sims4.commands.CommandType.Live)
def open_chat(token: str = "", _connection=None):
    output = sims4.commands.CheatOutput(_connection)
    if not valid_token(token):
        output("Expected a 64-character local token")
        return
    try:
        context = active_context()
    except ValueError as error:
        output(str(error))
        return
    if _chat_alarm is not None:
        if is_current_context(_chat_context):
            output("A reply is already pending")
            return
        clear_chat_alarm()

    sim_info = services.active_sim_info()
    # The stock text box otherwise truncates input to 20 characters.
    length = _TextInputLengthFixed.TunableFactory(
        locked_args={"max_length": MAX_PROMPT_LENGTH}
    ).default
    field = UiTextInput.TunableFactory(
        locked_args={"sort_order": 0, "length_restriction": length}
    ).default
    dialog = UiDialogTextInputOkCancel.TunableFactory().default(
        sim_info,
        title=localized("Новая реплика"),
        text=localized("Что вы хотите сказать? До {} символов.".format(MAX_PROMPT_LENGTH)),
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
        send_chat(sim_info, context, token, prompt)

    dialog.show_dialog(on_response=on_submit, icon_override=IconInfoData(obj_instance=sim_info))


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
