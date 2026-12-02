import json
import uuid

import services
import sims4.commands

from townwhisper_branch import local_data_path
from townwhisper_diagnostics import log
from townwhisper_native_speech import show_game_options


DEFAULTS = {
    "replace_stock_communication": False, "bubbles": True, "autonomy": False, "actions": False, "weighted_outcomes": False,
    "story_notes": False, "memory_panel": False, "promises": False, "invitations": False, "contextual_autonomy": False,
    "ordinary_socials": False, "phone_messages": False, "phone_initiative": False, "autonomy_limit": 3, "reply_language": "auto",
}
_session = None


def valid_value(key, value):
    if key == "reply_language":
        return value in ("auto", "ru", "en")
    if key == "ordinary_socials":
        return value is False
    if key == "autonomy_limit":
        return type(value) is int and 0 <= value <= 12
    return key in DEFAULTS and type(value) is bool


def load_settings():
    path = local_data_path("settings.json")
    try:
        saved = json.loads(path.read_text(encoding="utf-8")) if path else {}
    except (OSError, ValueError):
        saved = {}
    if not isinstance(saved, dict):
        saved = {}
    return {key: saved[key] if valid_value(key, saved.get(key)) else default for key, default in DEFAULTS.items()}


def get_setting(key):
    return load_settings()[key]


def save_setting(key, value):
    path = local_data_path("settings.json")
    if path is None or not valid_value(key, value):
        return False
    settings = load_settings()
    settings[key] = value
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        pending = path.with_suffix(".tmp")
        pending.write_text(json.dumps(settings), encoding="utf-8")
        pending.replace(path)
        if key in ("promises", "invitations") and value:
            from townwhisper_promise_ui import install_promise_alarm
            install_promise_alarm(services.current_zone())
        if key == "contextual_autonomy" and value:
            from townwhisper_director import director
            director.install_alarm(services.current_zone())
        return True
    except OSError:
        return False


def current(actor, zone):
    return services.current_zone() is zone and services.active_sim_info() is actor


@sims4.commands.Command("townwhisper.setting", command_type=sims4.commands.CommandType.Live)
def set_game_option(session: str = "", key: str = "", value: str = "", _connection=None):
    if _session is None or session != _session[0]:
        return
    _, actor, zone = _session
    if not current(actor, zone):
        return
    if key == "reply_language":
        parsed = value
    elif key == "autonomy_limit" and value.isascii() and value.isdecimal() and len(value) <= 2:
        parsed = int(value)
    else:
        parsed = {"0": False, "1": True}.get(value) if type(DEFAULTS.get(key)) is bool else None
    if save_setting(key, parsed):
        log("SETTING_OK", "Настройка сохранена", key)
        if key == "replace_stock_communication" and parsed:
            from phase0_dialogue import show_native_notice
            from townwhisper_phone import stock_replacement_ready
            if not stock_replacement_ready(actor):
                log("STOCK_FALLBACK", "Штатная связь пока доступна [TEL-07]")
                show_native_notice(actor, actor, "Townwhisper",
                                   "Штатная связь доступна. Подключите модель и откройте «Сообщения» [TEL-07].")
    else:
        from phase0_dialogue import show_native_notice
        log("SETTING_ERROR", "Настройка не сохранена")
        show_native_notice(actor, actor, "Townwhisper", "Не удалось сохранить настройку [CFG-01].")


def show_options(actor):
    global _session
    from phase0_dialogue import show_native_notice

    zone = services.current_zone()
    if zone is None or not current(actor, zone):
        show_native_notice(actor, actor, "Настройки Townwhisper", "Выберите активного сима и откройте телефон снова.")
        return False
    key = uuid.uuid4().hex
    _session = (key, actor, zone)

    def unavailable():
        show_native_notice(actor, actor, "Настройки Townwhisper", "Экран настроек не открылся. Перезапустите игру с новым HUD.")

    if not show_game_options(actor, key, load_settings(), lambda: current(actor, zone), unavailable):
        unavailable()
        return False
    return True
