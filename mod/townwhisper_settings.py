import json
import uuid

import services
import sims4.commands

from townwhisper_branch import local_data_path
from townwhisper_native_speech import show_game_options


DEFAULTS = {
    "bubbles": True, "autonomy": False, "actions": False, "weighted_outcomes": False,
    "story_notes": False, "memory_panel": False, "promises": False, "invitations": False, "contextual_autonomy": False,
    "ordinary_socials": False, "phone_messages": False, "phone_initiative": False, "autonomy_limit": 3, "reply_language": "auto",
}
LABELS = {
    "bubbles": "Облачки", "autonomy": "Автономные разговоры", "actions": "Действия симов",
    "weighted_outcomes": "Вес разговора", "story_notes": "Личность и заметки мира",
    "memory_panel": "Панель памяти", "promises": "Исполнение обещаний", "invitations": "Приглашения (эксперимент)",
    "ordinary_socials": "ИИ-реплики штатных действий",
    "phone_messages": "Переписка по телефону", "phone_initiative": "Первое сообщение от сима",
    "contextual_autonomy": "Контекстная автономия", "autonomy_limit": "Автономных запросов за час",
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
    if _session is None or session != _session[0] or value not in ("0", "1"):
        return
    _, actor, zone = _session
    if current(actor, zone) and key in ("bubbles", "autonomy", "actions") and not save_setting(key, value == "1"):
        from phase0_dialogue import show_reply
        show_reply(actor, "Настройки Townwhisper", "Не удалось записать настройку.")


@sims4.commands.Command("townwhisper.advanced", command_type=sims4.commands.CommandType.Live)
def open_advanced(session: str = "", _connection=None):
    if _session is None or session != _session[0]:
        return
    _, actor, zone = _session
    show_advanced(actor, zone)


def show_advanced(actor, zone=None):
    zone = services.current_zone() if zone is None else zone
    if zone is None or not current(actor, zone):
        return False
    show_fallback_option(actor, zone, tuple(DEFAULTS)[3:])
    return True


def show_options(actor):
    global _session
    zone = services.current_zone()
    if zone is None or not current(actor, zone):
        return False
    settings = load_settings()
    key = uuid.uuid4().hex
    _session = (key, actor, zone)
    def fallback():
        show_fallback_option(actor, zone, tuple(DEFAULTS))

    if not show_game_options(actor, key, settings, lambda: current(actor, zone), fallback):
        fallback()
    return True


def show_fallback_option(actor, zone, remaining):
    from ui.ui_dialog import UiDialogOkCancel
    from phase0_dialogue import localized

    if not current(actor, zone):
        return
    if not remaining:
        if get_setting("story_notes"):
            from townwhisper_forms import confirm

            def edit_story():
                if current(actor, zone):
                    from townwhisper_story_ui import offer_story_editor
                    offer_story_editor(actor, zone)

            confirm(actor, LABELS["story_notes"], "Открыть редактор персонажей и мира?", "Открыть", edit_story)
        return
    key = remaining[0]
    if key == "reply_language":
        from townwhisper_forms import text_form

        def choose(values):
            if current(actor, zone):
                option = {"1": "auto", "2": "ru", "3": "en"}.get(values["language"])
                if option:
                    save_setting(key, option)
                show_fallback_option(actor, zone, remaining[1:])

        selected = {"auto": "как у игрока", "ru": "русский", "en": "английский"}[get_setting(key)]
        text_form(actor, "Язык ответов · Townwhisper",
                  f"Сейчас: {selected}. Выберите 1 — как у игрока, 2 — русский, 3 — английский.",
                  (("language", 1, "Язык"),), choose,
                  on_cancel=lambda: show_fallback_option(actor, zone, remaining[1:]))
        return
    if key == "ordinary_socials":
        show_fallback_option(actor, zone, remaining[1:])
        return
    if key == "autonomy_limit":
        from townwhisper_forms import confirm, text_form

        def set_limit(values):
            if not current(actor, zone):
                return
            entered = values["limit"]
            if entered.isascii() and entered.isdecimal():
                save_setting(key, int(entered))
            show_fallback_option(actor, zone, remaining[1:])

        def edit_limit():
            text_form(actor, "Настройки Townwhisper", f"{LABELS[key]}: {get_setting(key)}. Введите от 0 до 12.",
                      (("limit", 2, LABELS[key]),), set_limit,
                      on_cancel=lambda: show_fallback_option(actor, zone, remaining[1:]))

        confirm(actor, "Настройки Townwhisper", f"{LABELS[key]}: {get_setting(key)}.",
                "Изменить", edit_limit, on_cancel=lambda: show_fallback_option(actor, zone, remaining[1:]))
        return
    was_enabled = get_setting(key)
    dialog = UiDialogOkCancel.TunableFactory().default(
        actor, title=localized("Настройки Townwhisper"), text=localized(LABELS[key]),
        text_ok=localized("Выключить" if was_enabled else "Включить"),
        text_cancel=localized("Оставить как есть"),
    )

    def apply(response):
        if current(actor, zone):
            if response.accepted:
                save_setting(key, not was_enabled)
            show_fallback_option(actor, zone, remaining[1:])

    dialog.show_dialog(on_response=apply)
