"""Native dialogs and nonblocking local-service requests for phone features."""
import queue
import time

import alarms
import clock
from distributor.shared_messages import IconInfoData
from sims4.collections import AttributeDict
from ui.ui_dialog import UiDialogOkCancel
from ui.ui_dialog_generic import UiDialogTextInputOkCancel
from ui.ui_text_input import UiTextInput, _TextInputLengthFixed


_request_alarms = set()


def text_form(actor, title, body, fields, on_submit, button="Сохранить", portrait=None, on_cancel=None, initial=None):
    from phase0_dialogue import localized

    inputs = AttributeDict()
    for index, (key, limit, _) in enumerate(fields):
        length = _TextInputLengthFixed.TunableFactory(locked_args={"max_length": limit}).default
        inputs[key] = UiTextInput.TunableFactory(locked_args={
            "sort_order": index, "length_restriction": length,
        }).default
    dialog = UiDialogTextInputOkCancel.TunableFactory().default(
        actor, title=localized(title), text=localized(body), text_inputs=inputs,
        text_ok=localized(button), text_cancel=localized("Закрыть"),
    )

    def submit(response):
        if response.accepted:
            values = response.text_input_responses
            on_submit({key: values.get(key, (initial or {}).get(key, "")).strip()[:limit] for key, limit, _ in fields})
        elif on_cancel is not None:
            on_cancel()

    options = {}
    if initial is not None:
        options["text_input_overrides"] = {key: localized(initial.get(key, "")) for key, _, _ in fields}
    dialog.show_dialog(on_response=submit, icon_override=IconInfoData(obj_instance=portrait or actor), **options)


def confirm(actor, title, body, button, on_confirm, on_cancel=None):
    from phase0_dialogue import localized

    dialog = UiDialogOkCancel.TunableFactory().default(
        actor, title=localized(title), text=localized(body),
        text_ok=localized(button), text_cancel=localized("Отмена"),
    )
    def submit(response):
        if response.accepted:
            on_confirm()
        elif on_cancel is not None:
            on_cancel()

    dialog.show_dialog(on_response=submit)


def service_request(actor, path, payload, token, is_current, callback, timeout=10, transport=None, on_error=None):
    from phase0_dialogue import request_async
    from townwhisper_diagnostics import log
    from phase0_wire import post_json

    if not is_current():
        return
    endpoint = path or "/v1/dialogue/turn"
    if endpoint != "/v1/promises/due":
        log("HTTP_SEND", "Запрос отправлен", endpoint)
    pending = request_async(transport or (lambda data, auth: post_json(path, data, auth, max_response=24576)),
                            payload, token)
    deadline = time.monotonic() + timeout

    def stop(alarm):
        _request_alarms.discard(alarm)
        alarms.cancel_alarm(alarm)

    def finish(alarm):
        if not is_current():
            stop(alarm)
            if endpoint != "/v1/promises/due":
                log("HTTP_STALE", "Устаревший запрос отброшен", endpoint)
            return
        try:
            result = pending.get_nowait()
        except queue.Empty:
            if time.monotonic() < deadline:
                return
            result = "request_timeout"
        stop(alarm)
        if endpoint != "/v1/promises/due" or isinstance(result, dict) and result.get("promise"):
            if isinstance(result, dict):
                log("HTTP_OK", "Получен ответ сервера", endpoint)
            else:
                log("HTTP_ERROR", "Сервис недоступен или истекло ожидание", endpoint + " " + str(result))
        if not isinstance(result, dict) and on_error is not None:
            on_error(result)
        else:
            callback(result if isinstance(result, dict) else None)

    # Cross-zone alarms are explicitly canceled when their game context expires.
    alarm = alarms.add_alarm_real_time(actor, clock.interval_in_real_seconds(.5), finish, repeating=True, cross_zone=True)
    if alarm is not None:
        _request_alarms.add(alarm)
    elif on_error is not None:
        log("HTTP_ERROR", "Игра не создала таймер ожидания", endpoint)
        on_error("service_unavailable")
    else:
        log("HTTP_ERROR", "Игра не создала таймер ожидания", endpoint)
        callback(None)
