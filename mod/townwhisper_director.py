import time
from functools import wraps

import services
from event_testing.test_events import TestEvent
from relationships.relationship_track import RelationshipTrack
from sims.sim import Sim
from zone import Zone

from phase0_dialogue import sim_name
from townwhisper_director_rules import InitiativeBudget, greeting


def enabled():
    from townwhisper_settings import get_setting
    return get_setting("autonomy")


def show_initiative_settings(actor):
    from townwhisper_settings import show_options
    return show_options(actor)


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
        from phase0_dialogue import start_autonomous_chat
        return start_autonomous_chat(actor, contact, text)


director = ConversationDirector()


def register_on_load(original):
    @wraps(original)
    def on_load(zone, *args, **kwargs):
        result = original(zone, *args, **kwargs)
        manager = services.get_event_manager()
        if manager is not None:
            manager.register_single_event(director, TestEvent.InteractionComplete)
        from townwhisper_settings import get_setting
        if get_setting("promises"):
            from townwhisper_promise_ui import install_promise_alarm
            install_promise_alarm(zone)
        return result
    return on_load


Zone.on_loading_screen_animation_finished = register_on_load(Zone.on_loading_screen_animation_finished)
