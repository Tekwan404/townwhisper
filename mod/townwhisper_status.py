"""Status is a phone page. The health query does not call the model."""
import services
import sims4.commands

from phase0_wire import get_health
from townwhisper_diagnostics import BUILD, game_version, log, recent
from townwhisper_forms import service_request
from townwhisper_native_speech import send_widget_frame
from townwhisper_settings import current
from townwhisper_speech_wire import HUD_DIALOGUE_PREFIX, encode_hud


@sims4.commands.Command("townwhisper.status", command_type=sims4.commands.CommandType.Live)
def open_status(_connection=None):
    from phase0_dialogue import show_native_notice

    actor, zone = services.active_sim_info(), services.current_zone()
    if actor is None or zone is None:
        return
    log("STATUS_OPEN", "Открыто состояние телефона")
    history = recent()

    def valid():
        return current(actor, zone)

    def unavailable():
        show_native_notice(actor, actor, "Townwhisper", "Экран состояния не загрузился [UI-01].")

    def render(server, model):
        events = [event[:72] for event in history]
        while True:
            try:
                frame = encode_hud(HUD_DIALOGUE_PREFIX, "status", BUILD, game_version(), server, model, *events)
                break
            except ValueError:
                # Allocate less space per event before dropping any of the twenty entries.
                limit = max(map(len, events)) - 4
                events = [event[:limit] for event in events]
        if not send_widget_frame(actor, frame, valid, HUD_DIALOGUE_PREFIX, "hud-status-received", unavailable):
            unavailable()

    render("Проверяем связь", "Ожидаем сервер")

    def finished(result):
        source = result.get("source") if result else None
        descriptions = {"model": "Настроена, запрос не выполнялся",
                        "fixture": "Тестовые ответы", "offline": "Модель не подключена"}
        if source in descriptions:
            log("HEALTH_OK", "Сервер доступен", source)
            model = descriptions[source]
            if source == "model":
                name, remaining = str(result.get("model") or "")[:45], result.get("calls_remaining")
                model = "{} · осталось {}".format(name, remaining) if type(remaining) is int else name
            render("На связи", model)
        else:
            log("HEALTH_ERROR", "Нет связи с сервером")
            render("Нет связи [NET-01]", "Статус недоступен")

    service_request(actor, "/health", {}, "", valid, finished, timeout=5,
                    transport=lambda _data, _token: get_health())
