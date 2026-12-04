import json
import uuid

import services
import sims4.commands

from townwhisper_branch import local_data_path
from townwhisper_diagnostics import log
from townwhisper_slice import dev_enabled
from townwhisper_native_speech import show_game_options


APPEARANCE_FIELDS = {
    "phone_theme": ("dusk", "sunrise", "rain"),
    "phone_size": ("standard", "compact", "large"),
    "bubble_style": ("paper", "night", "contrast"),
}
DEFAULTS = {
    "messenger_replaces_stock": False, "bubbles": True, "autonomy": False, "actions": False, "weighted_outcomes": False,
    "story_notes": False, "memory_panel": False, "promises": False, "invitations": True, "contextual_autonomy": False,
    "ordinary_socials": False, "phone_messages": False, "phone_initiative": False, "autonomy_limit": 3, "reply_language": "auto",
    **{key: choices[0] for key, choices in APPEARANCE_FIELDS.items()},
}
PLAYER_OPTIONS = frozenset(("bubbles", "reply_language", "invitations"))
DEV_OPTIONS = frozenset(DEFAULTS) - PLAYER_OPTIONS - APPEARANCE_FIELDS.keys() - {"phone_messages"}
_session = None
_appearance_session = None


def valid_value(key, value):
    if key in APPEARANCE_FIELDS:
        return value in APPEARANCE_FIELDS[key]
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
    return False if key in DEV_OPTIONS and key != "autonomy_limit" and not dev_enabled() else load_settings()[key]


def write_settings(settings):
    path = local_data_path("settings.json")
    if path is None:
        return False
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        pending = path.with_suffix(".tmp")
        pending.write_text(json.dumps(settings), encoding="utf-8")
        pending.replace(path)
        return True
    except OSError:
        return False


def save_setting(key, value):
    if not valid_value(key, value):
        return False
    settings = load_settings()
    settings[key] = value
    if not write_settings(settings):
        return False
    if key in ("promises", "invitations") and value:
        from townwhisper_promise_ui import install_promise_alarm
        install_promise_alarm(services.current_zone())
    if key == "contextual_autonomy" and value:
        from townwhisper_director import director
        director.install_alarm(services.current_zone())
    return True


def get_appearance():
    settings = load_settings()
    return tuple(settings[key] for key in APPEARANCE_FIELDS)


def save_appearance(theme, size, bubble_style):
    changed = dict(zip(APPEARANCE_FIELDS, (theme, size, bubble_style)))
    if not all(valid_value(key, value) for key, value in changed.items()):
        return False
    settings = load_settings()
    settings.update(changed)
    return write_settings(settings)


def close_appearance():
    global _appearance_session
    _appearance_session = None


@sims4.commands.Command("townwhisper.appearance", command_type=sims4.commands.CommandType.Live)
def appearance(command: str = "", _connection=None):
    global _appearance_session
    from townwhisper_native_speech import send_widget_frame
    from townwhisper_speech_wire import HUD_DIALOGUE_PREFIX, encode_hud

    if command in ("open", "sync"):
        actor, zone = services.active_sim_info(), services.current_zone()
        if actor is None or zone is None:
            return

        def valid():
            return current(actor, zone)

        if command == "sync":
            send_widget_frame(actor, encode_hud(HUD_DIALOGUE_PREFIX, "appearance_state", *get_appearance()),
                              valid, HUD_DIALOGUE_PREFIX)
            return
        from townwhisper_phone import phone_home

        phone_home("home")
        key = uuid.uuid4().hex
        _appearance_session = (key, actor, zone)

        def unavailable():
            from phase0_dialogue import show_native_notice
            show_native_notice(actor, actor, "Townwhisper", "Оформление не открылось [UI-01].")

        frame = encode_hud(HUD_DIALOGUE_PREFIX, "appearance_editor", key, *get_appearance())
        if not send_widget_frame(actor, frame, valid, HUD_DIALOGUE_PREFIX, "hud-appearance-received", unavailable):
            unavailable()
        return

    parts = command.split("x")
    session = _appearance_session
    if session is None or len(parts) < 2 or parts[0] != session[0]:
        return
    key, actor, zone = session

    def valid_session():
        return _appearance_session is session and current(actor, zone)

    if not valid_session():
        return
    if parts[1:] == ["close"]:
        close_appearance()
        return
    if len(parts) == 5 and parts[1] == "apply":
        saved = save_appearance(*parts[2:])
        if saved:
            log("APPEARANCE_SAVED", "Оформление телефона сохранено", " ".join(parts[2:]))
        values = (key, "ok", *get_appearance()) if saved else (key, "error")
        frame = encode_hud(HUD_DIALOGUE_PREFIX, "appearance_result", *values)
        send_widget_frame(actor, frame, valid_session, HUD_DIALOGUE_PREFIX)


def current(actor, zone):
    return services.current_zone() is zone and services.active_sim_info() is actor


@sims4.commands.Command("townwhisper.setting", command_type=sims4.commands.CommandType.Live)
def set_game_option(session: str = "", key: str = "", value: str = "", _connection=None):
    if (key not in PLAYER_OPTIONS and not dev_enabled()) or _session is None or session != _session[0]:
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

    options = {name: value for name, value in load_settings().items() if name in PLAYER_OPTIONS or (dev_enabled() and name not in APPEARANCE_FIELDS)}
    if not show_game_options(actor, key, options, lambda: current(actor, zone), unavailable):
        unavailable()
        return False
    return True
