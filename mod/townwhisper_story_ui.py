import services
from relationships.relationship_track import RelationshipTrack
from ui.ui_dialog_picker import SimPickerRow, UiSimPicker

from townwhisper_branch import current_branch
from townwhisper_contacts import read_contacts
from townwhisper_forms import service_request, text_form
from townwhisper_native_speech import _trace
from townwhisper_settings import current, get_setting

FIELDS = (
    ("speech_traits", 240, "Черты речи"),
    ("background", 800, "Предыстория"),
    ("world_notes", 1000, "Заметки мира"),
)


def offer_story_editor(actor, zone, from_hub=False, subject=None):
    from phase0_dialogue import localized, read_local_token, show_reply, sim_name, valid_token

    branch = current_branch(services)
    token = read_local_token()
    title = "Личность и мир · Townwhisper"

    def valid():
        return current(actor, zone) and (from_hub or get_setting("story_notes")) and current_branch(services) == branch

    if branch is None or not valid_token(token):
        show_reply(actor, title, "Откройте сохранённую игру с настроенным локальным сервисом.")
        return

    manager = services.sim_info_manager()
    contacts = read_contacts(actor, manager.get, RelationshipTrack.FRIENDSHIP_TRACK, RelationshipTrack.ROMANCE_TRACK)
    subjects = {sim.sim_id: sim for sim in [actor] + [entry[0] for entry in contacts]}
    picker = UiSimPicker.TunableFactory().default(
        actor, title=localized(title), text=localized("Выберите сима. Заметки мира общие для сохранения."),
        text_ok=localized("Редактировать"), text_cancel=localized("Закрыть"), should_show_names=True,
    )
    for sim in subjects.values():
        picker.add_row(SimPickerRow(sim.sim_id, name=localized(sim_name(sim))(), tag=sim.sim_id))

    def select(dialog):
        if dialog.accepted and valid():
            selected = dialog.get_result_tags()
            if selected and selected[0] in subjects:
                edit(subjects[selected[0]])

    def edit(sim):
        scope = {"branch_id": branch, "sim_id": str(sim.sim_id)}

        def show_notes(notes):
            if notes is None:
                show_reply(actor, title, "Не удалось загрузить заметки.")
                return
            labels = ", ".join(f"{label} ({limit})" for _, limit, label in FIELDS)
            body = f"{sim_name(sim)}\nПоля сверху вниз: {labels}."
            if not get_setting("story_notes"):
                body += "\nИспользование заметок в ответах включается в настройках."

            def save(values):
                service_request(actor, "/v1/story", dict(scope, mode="write", notes=values), token, valid,
                                lambda result: show_reply(actor, title, "Сохранено." if result else "Не удалось сохранить."))

            try:
                text_form(actor, title, body, FIELDS, save, portrait=sim, initial=notes)
            except (AttributeError, TypeError, ValueError, RuntimeError):
                _trace("story-input-unavailable")
                show_reply(actor, title, "Редактор недоступен в этой версии игры.")

        service_request(actor, "/v1/story", dict(scope, mode="read"), token, valid, show_notes)

    if subject is not None:
        edit(subject)
    else:
        picker.show_dialog(on_response=select)
