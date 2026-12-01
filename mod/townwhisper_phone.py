import services
from relationships.relationship_track import RelationshipTrack
from ui.ui_dialog_picker import SimPickerRow, UiSimPicker

from phase0_dialogue import localized, open_phone_chat, show_reply, sim_name
from townwhisper_contacts import describe_relationship, read_contacts


def open_contacts(actor):
    zone = services.current_zone()
    active = services.active_sim_info()
    if zone is None or active is None or active.sim_id != actor.sim_id:
        return False
    manager = services.sim_info_manager()
    contacts = read_contacts(
        actor, manager.get, RelationshipTrack.FRIENDSHIP_TRACK, RelationshipTrack.ROMANCE_TRACK
    )
    if not contacts:
        show_reply(actor, "Townwhisper · Контакты", "Здесь появятся знакомые активного сима.")
        return True

    descriptions = {}
    picker = UiSimPicker.TunableFactory().default(
        actor,
        title=localized("Townwhisper · Контакты"),
        text=localized("Кому написать?"),
        text_ok=localized("Написать"),
        text_cancel=localized("Закрыть"),
        should_show_names=True,
    )
    for sim, friendship, romance in contacts:
        description = describe_relationship(friendship, romance)
        descriptions[sim.sim_id] = description
        picker.add_row(SimPickerRow(
            sim.sim_id, name=localized(sim_name(sim))(), row_description=localized(description)(), tag=sim.sim_id
        ))

    def on_select(dialog):
        if not dialog.accepted or services.current_zone() is not zone:
            return
        selected = dialog.get_result_tags()
        if not selected or selected[0] not in descriptions:
            return
        sim_id = selected[0]
        recipient = services.sim_info_manager().get(sim_id)
        if recipient is not None:
            open_phone_chat(actor, recipient, descriptions[sim_id])

    picker.show_dialog(on_response=on_select)
    return True
