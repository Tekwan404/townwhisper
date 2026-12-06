# Python 3.7 compatible (The Sims 4 runtime)
import json
import uuid

import services
import sims4.commands

from townwhisper_branch import local_data_path
from townwhisper_diagnostics import log
from townwhisper_native_speech import show_game_options


APPEARANCE_FIELDS = {
    "phone_theme": ("dusk", "sunrise", "rain", "paper", "contrast"),
    "phone_size": ("standard", "compact", "large"),
    "bubble_style": ("paper", "night", "contrast"),
}

UI_DISPLAY_ENUMS = {
    "dialogue_size": ("compact", "standard", "wide", "large"),
    "bubble_duration_mode": ("auto", "fixed", "manual"),
    "hud_position": ("top_left", "mid_left", "bottom_left", "top_right", "bottom_right", "hidden"),
    "effects_mode": ("full", "subtle", "off"),
}

DEFAULTS = {
    "messenger_replaces_stock": True,
    "bubbles": True,
    "autonomy": True,
    "actions": True,
    "weighted_outcomes": True,
    "story_notes": True,
    "memory_panel": True,
    "promises": True,
    "invitations": True,
    "contextual_autonomy": True,
    "ordinary_socials": False,
    "phone_messages": True,
    "phone_initiative": True,
    "phone_moodlets": True,
    "show_thoughts": True,
    "gossip_enabled": True,
    "memory_reflections": True,
    "economy_transfers": True,
    "wickedwhims_enabled": False,
    "coop_enabled": True,
    "autonomy_limit": 4,
    "autonomy_cooldown": 120,
    "drama_level": "normal",
    "reply_language": "auto",
    "phone_theme": "dusk",
    "phone_size": "standard",
    "bubble_style": "paper",
    "dialogue_size": "standard",
    "bubble_duration_mode": "auto",
    "bubble_duration_sec": 12,
    "font_scale": 100,
    "bubble_opacity": 96,
    "hud_position": "bottom_right",
    "effects_mode": "full",
}

_session = None
_appearance_session = None
_ui_modified_locally = False
_ui_rev = 0

UI_SYNC_KEYS = (
    "hud_position",
    "phone_theme",
    "dialogue_size",
    "bubble_duration_mode",
    "bubble_duration_sec",
    "font_scale",
    "bubble_opacity",
    "effects_mode",
    "show_thoughts",
)


def valid_value(key, value):
    if key in APPEARANCE_FIELDS:
        return value in APPEARANCE_FIELDS[key]
    if key in UI_DISPLAY_ENUMS:
        return value in UI_DISPLAY_ENUMS[key]
    if key == "reply_language":
        return value in ("auto", "ru", "en")
    if key == "drama_level":
        return value in ("low", "normal", "high")
    if key == "ordinary_socials":
        return value is False
    if key == "autonomy_limit":
        return type(value) is int and 0 <= value <= 12
    if key == "autonomy_cooldown":
        return type(value) is int and 30 <= value <= 600
    if key == "bubble_duration_sec":
        return type(value) is int and 3 <= value <= 30
    if key == "font_scale":
        return type(value) is int and 85 <= value <= 130
    if key == "bubble_opacity":
        return type(value) is int and 70 <= value <= 100
    return key in DEFAULTS and type(value) is bool


def load_settings():
    path = local_data_path("settings.json")
    try:
        saved = json.loads(path.read_text(encoding="utf-8")) if path else {}
    except (OSError, ValueError):
        saved = {}
    if not isinstance(saved, dict):
        saved = {}
    return {
        key: saved[key] if valid_value(key, saved.get(key)) else default
        for key, default in DEFAULTS.items()
    }


def get_setting(key):
    return load_settings()[key]


def write_settings(settings):
    path = local_data_path("settings.json")
    if path is None:
        return False
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        pending = path.with_suffix(".tmp")
        pending.write_text(json.dumps(settings, indent=2), encoding="utf-8")
        pending.replace(path)
        return True
    except OSError:
        return False


def save_setting(key, value):
    global _ui_modified_locally, _ui_rev
    if not valid_value(key, value):
        return False
    settings = load_settings()
    settings[key] = value
    if not write_settings(settings):
        return False
    if key in UI_SYNC_KEYS or key in APPEARANCE_FIELDS:
        _ui_modified_locally = True
        _ui_rev += 1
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
    global _ui_modified_locally, _ui_rev
    changed = dict(zip(APPEARANCE_FIELDS, (theme, size, bubble_style)))
    if not all(valid_value(key, value) for key, value in changed.items()):
        return False
    settings = load_settings()
    settings.update(changed)
    if not write_settings(settings):
        return False
    _ui_modified_locally = True
    _ui_rev += 1
    return True


def ui_sync_payload(settings=None):
    current_settings = settings if settings is not None else load_settings()
    payload = {}
    for key in UI_SYNC_KEYS:
        target = "theme" if key == "phone_theme" else key
        payload[target] = current_settings[key]
    return payload


def push_ui_state(actor, zone=None, settings=None):
    from townwhisper_native_speech import send_widget_frame
    from townwhisper_speech_wire import HUD_DIALOGUE_PREFIX, encode_hud

    target_zone = zone if zone is not None else services.current_zone()
    if actor is None or target_zone is None:
        return False
    current_settings = settings if settings is not None else load_settings()
    values = [
        "1" if (key == "show_thoughts" and current_settings[key]) else (
            "0" if key == "show_thoughts" else current_settings[key]
        )
        for key in UI_SYNC_KEYS
    ]
    frame = encode_hud(HUD_DIALOGUE_PREFIX, "studio_ui", *values)
    return send_widget_frame(actor, frame, lambda: current(actor, target_zone), HUD_DIALOGUE_PREFIX)


def sync_ui_to_server(actor, zone=None, settings=None):
    try:
        from phase0_dialogue import read_local_token, valid_token
        from townwhisper_forms import service_request
    except ImportError:
        return False

    target_zone = zone if zone is not None else services.current_zone()
    token = read_local_token()
    if actor is None or target_zone is None or not valid_token(token):
        return False
    payload = ui_sync_payload(settings)
    service_request(
        actor,
        "/v1/studio/ui-settings",
        payload,
        token,
        lambda: current(actor, target_zone),
        lambda _: None,
        timeout=4,
    )
    return True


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
            send_widget_frame(
                actor,
                encode_hud(HUD_DIALOGUE_PREFIX, "appearance_state", *get_appearance()),
                valid,
                HUD_DIALOGUE_PREFIX,
            )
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
            settings = load_settings()
            push_ui_state(actor, zone, settings)
            sync_ui_to_server(actor, zone, settings)
        values = (key, "ok", *get_appearance()) if saved else (key, "error")
        frame = encode_hud(HUD_DIALOGUE_PREFIX, "appearance_result", *values)
        send_widget_frame(actor, frame, valid_session, HUD_DIALOGUE_PREFIX)


@sims4.commands.Command("townwhisper.sync_ui", command_type=sims4.commands.CommandType.Live)
def sync_ui(_connection=None):
    from phase0_dialogue import read_local_token, valid_token
    from townwhisper_forms import service_request

    actor, zone = services.active_sim_info(), services.current_zone()
    if actor is None or zone is None:
        return
    start_rev = _ui_rev

    def valid():
        return current(actor, zone)

    def render(remote):
        settings = load_settings()
        if remote and _ui_rev == start_rev and not _ui_modified_locally:
            changed = False
            for key in UI_SYNC_KEYS:
                value = remote.get("theme" if key == "phone_theme" else key)
                if valid_value(key, value) and settings.get(key) != value:
                    settings[key] = value
                    changed = True
            if changed:
                write_settings(settings)
        push_ui_state(actor, zone, settings)

    token = read_local_token()
    if valid_token(token):
        service_request(actor, "/v1/studio/game-ui-settings", {}, token, valid, render, timeout=4)
    else:
        render(None)


def current(actor, zone):
    return services.current_zone() is zone and services.active_sim_info() is actor


@sims4.commands.Command("townwhisper.setting", command_type=sims4.commands.CommandType.Live)
def set_game_option(session: str = "", key: str = "", value: str = "", _connection=None):
    if _session is None or session != _session[0]:
        return
    _, actor, zone = _session
    if not current(actor, zone):
        return
    if key in ("reply_language", "drama_level") or key in UI_DISPLAY_ENUMS:
        parsed = value
    elif key in ("autonomy_limit", "autonomy_cooldown", "bubble_duration_sec", "font_scale", "bubble_opacity") and value.isascii() and value.isdecimal() and len(value) <= 3:
        parsed = int(value)
    else:
        parsed = {"0": False, "1": True}.get(value) if type(DEFAULTS.get(key)) is bool else None
    if save_setting(key, parsed):
        log("SETTING_OK", "Настройка сохранена", key)
        if key in UI_SYNC_KEYS:
            settings = load_settings()
            push_ui_state(actor, zone, settings)
            sync_ui_to_server(actor, zone, settings)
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

    options = {name: value for name, value in load_settings().items() if name not in APPEARANCE_FIELDS}
    if not show_game_options(actor, key, options, lambda: current(actor, zone), unavailable):
        unavailable()
        return False
    return True
