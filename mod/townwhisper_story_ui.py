import services

from townwhisper_branch import current_branch
from townwhisper_forms import confirm, service_request, text_form
from townwhisper_settings import current, get_setting


FIELDS = (
    ("speech_traits", 240, "Черты речи"),
    ("background", 800, "Предыстория"),
    ("world_notes", 1000, "Заметки мира"),
)


def offer_story_editor(actor, zone):
    from phase0_dialogue import read_local_token, show_reply, sim_name, valid_token

    branch = current_branch(services)
    token = read_local_token()
    title = "Личность и мир · Townwhisper"
    scope = {"branch_id": branch, "sim_id": str(actor.sim_id)}

    def valid():
        return current(actor, zone) and get_setting("story_notes") and current_branch(services) == branch

    def edit():
        if not valid():
            return
        if branch is None or not valid_token(token):
            show_reply(actor, title, "Откройте сохранённую игру с настроенным локальным сервисом.")
            return
        service_request(actor, "/v1/story", dict(scope, mode="read"), token, valid, show_notes)

    def show_notes(notes):
        if notes is None:
            show_reply(actor, title, "Не удалось загрузить заметки.")
            return
        lines = [sim_name(actor) + ". Поля сверху вниз. Пустое поле очищает прежнюю запись."]
        lines.extend(f"{label} · до {limit}\n{notes.get(key) or 'Пусто'}" for key, limit, label in FIELDS)

        def save(values):
            service_request(actor, "/v1/story", dict(scope, mode="write", notes=values), token, valid,
                            lambda result: show_reply(actor, title, "Сохранено." if result else "Не удалось сохранить."))

        text_form(actor, title, "\n\n".join(lines), FIELDS, save)

    confirm(actor, title, "Редактировать личность активного сима и заметки текущего сохранения?", "Открыть", edit)
