"""Status is a phone page. The health query does not call the model."""
import services
import sims4.commands

from phase0_wire import get_health
from townwhisper_branch import current_branch
from townwhisper_diagnostics import BUILD, game_version, log, recent
from townwhisper_forms import service_request
from townwhisper_native_speech import compact_hud, send_widget_frame
from townwhisper_settings import current
from townwhisper_slice import dev_enabled
from townwhisper_speech_wire import HUD_DIALOGUE_PREFIX, encode_hud


@sims4.commands.Command("townwhisper.status", command_type=sims4.commands.CommandType.Live)
def open_status(_connection=None):
    from phase0_dialogue import show_native_notice

    actor, zone = services.active_sim_info(), services.current_zone()
    if actor is None or zone is None:
        return
    branch = current_branch(services)
    show_diagnostics = dev_enabled()
    log("STATUS_OPEN", "Открыто состояние телефона")

    def valid():
        return current(actor, zone) and current_branch(services) == branch

    def unavailable():
        show_native_notice(actor, actor, "Townwhisper", "Не удалось открыть экран связи.")

    def render(server, model):
        if show_diagnostics:
            events = [compact_hud(event, 90) for event in recent()]
            frame = encode_hud(HUD_DIALOGUE_PREFIX, "status_debug", server, model, BUILD, game_version(), *events)
        else:
            frame = encode_hud(HUD_DIALOGUE_PREFIX, "status", server, model)
        if not send_widget_frame(actor, frame, valid, HUD_DIALOGUE_PREFIX, "hud-status-received", unavailable):
            unavailable()

    render("Проверяем связь", "Ожидаем сервер")

    def finished(result):
        source = result.get("source") if result else None
        descriptions = {"model": "Ответы доступны", "fixture": "Ответы доступны",
                        "offline": "Ответы недоступны"}
        if source in descriptions:
            log("HEALTH_OK", "Сервер доступен", source)
            model = "Тестовые ответы" if show_diagnostics and source == "fixture" else descriptions[source]
            render("На связи", model)
        else:
            log("HEALTH_ERROR", "Нет связи с сервером")
            render("Нет связи", "Статус недоступен")

    service_request(actor, "/health", {}, "", valid, finished, timeout=5,
                    transport=lambda _data, _token: get_health())
