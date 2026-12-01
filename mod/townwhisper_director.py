import time
from functools import wraps

import services
from distributor.shared_messages import IconInfoData
from event_testing.test_events import TestEvent
from relationships.relationship_track import RelationshipTrack
from sims.sim import Sim
from ui.ui_dialog import ButtonType, UiDialogOkCancel, UiDialogResponse
from ui.ui_dialog_notification import UiDialogNotification
from zone import Zone

from phase0_dialogue import localized, open_pie_chat, show_reply, sim_name
from townwhisper_branch import local_data_path
from townwhisper_director_rules import InitiativeBudget, greeting


def enabled():
    path = local_data_path("initiatives.enabled")
    return path is not None and path.is_file()


def show_initiative_settings(actor):
    path = local_data_path("initiatives.enabled")
    if path is None:
        show_reply(actor, "Инициативы · Townwhisper", "Локальные настройки недоступны.")
        return False
    was_enabled = enabled()
    dialog = UiDialogOkCancel.TunableFactory().default(
        actor, title=localized("Инициативы · Townwhisper"),
        text=localized("Знакомый сим может предложить разговор после обычного общения. "
                       "Инициативы работают локально."),
        text_ok=localized("Выключить" if was_enabled else "Включить"),
        text_cancel=localized("Закрыть"),
    )

    def apply(response):
        if not response.accepted or enabled() != was_enabled:
            return
        try:
            if was_enabled:
                path.unlink()
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
        except OSError:
            show_reply(actor, "Инициативы · Townwhisper", "Не удалось записать настройку.")

    dialog.show_dialog(on_response=apply)
    return True


class ConversationDirector:
    def __init__(self):
        self.budget = InitiativeBudget()

    def handle_event(self, sim_info, event, resolver):
        active = services.active_sim_info()
        if active is None or sim_info is None or sim_info.sim_id != active.sim_id:
            return
        interaction = resolver.get_resolved_arg("interaction")
        if interaction is None or not interaction.is_social or not enabled():
            return
        actor, target = interaction.sim, interaction.target
        if not isinstance(actor, Sim) or not isinstance(target, Sim):
            return
        if actor.sim_id == active.sim_id:
            contact = target.sim_info
        elif target.sim_id == active.sim_id:
            contact = actor.sim_info
        else:
            return
        if contact.sim_id == active.sim_id or not contact.is_human:
            return
        tracker = contact.relationship_tracker
        friendship = tracker.get_relationship_score(active.sim_id, track=RelationshipTrack.FRIENDSHIP_TRACK)
        romance = tracker.get_relationship_score(active.sim_id, track=RelationshipTrack.ROMANCE_TRACK)
        text = greeting(sim_name(active), friendship, romance)
        if text and self.budget.allow(time.monotonic(), (active.sim_id, contact.sim_id)):
            self.notify(active, contact, text)

    def notify(self, actor, contact, text):
        zone = services.current_zone()
        reply = UiDialogResponse(dialog_response_id=ButtonType.DIALOG_RESPONSE_OK, text=localized("Ответить"))
        dialog = UiDialogNotification.TunableFactory().default(
            actor, title=localized(sim_name(contact) + " · Townwhisper"), text=localized(text), ui_responses=(reply,)
        )

        def continue_chat(response):
            if response.accepted and enabled() and services.current_zone() is zone:
                open_pie_chat(actor, contact)

        dialog.show_dialog(on_response=continue_chat, icon_override=IconInfoData(obj_instance=contact))


director = ConversationDirector()


def register_on_load(original):
    @wraps(original)
    def on_load(zone, *args, **kwargs):
        result = original(zone, *args, **kwargs)
        manager = services.get_event_manager()
        if manager is not None:
            manager.register_single_event(director, TestEvent.InteractionComplete)
        return result
    return on_load


Zone.on_loading_screen_animation_finished = register_on_load(Zone.on_loading_screen_animation_finished)
