import time
from functools import wraps

import services
from event_testing.test_events import TestEvent
from relationships.relationship_track import RelationshipTrack
from sims.sim import Sim
from zone import Zone

from phase0_dialogue import sim_name
from townwhisper_director_rules import ContactObservations, InitiativeBudget, TOPICS, greeting


def enabled():
    from townwhisper_settings import get_setting
    return get_setting("autonomy")


def show_initiative_settings(actor):
    from townwhisper_settings import show_options
    return show_options(actor)


class ConversationDirector:
    def __init__(self):
        self.budget = InitiativeBudget()
        self.observations = ContactObservations()
        self.zone = None
        self.alarm = None
        self.scope = None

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
        if text:
            self.launch(active, contact, text, "social_completed")

    def launch(self, actor, contact, text, reason):
        from townwhisper_settings import get_setting

        now = time.monotonic()
        pair = tuple(sorted((actor.sim_id, contact.sim_id)))
        previous = self.budget.last
        if not self.budget.allow(now, pair, limit=get_setting("autonomy_limit")):
            return False
        invitation = reason == "new_day" and get_setting("invitations") and not get_setting("phone_initiative")
        phone = reason == "new_day" and get_setting("phone_messages") and get_setting("phone_initiative")
        if invitation:
            from townwhisper_thread import start_incoming
            started = start_incoming(
                actor, contact, "Напиши первым и предложи зайти к собеседнику через час. Дождись его согласия."
            )
        elif phone:
            from townwhisper_thread import start_incoming
            started = start_incoming(actor, contact, TOPICS["first_message"])
        else:
            started = self.notify(actor, contact, text)
        if not started:
            self.budget.contacts.pop(pair, None)
            self.budget.last = previous
            return False
        from townwhisper_native_speech import _trace
        _trace("director-" + reason + ("-invitation" if invitation else "-phone" if phone else ""))
        return True

    def install_alarm(self, zone):
        import alarms
        import clock
        from townwhisper_native_speech import _trace

        if zone is None or zone is self.zone:
            return
        self.zone = zone
        try:
            self.alarm = alarms.add_alarm(zone, clock.interval_in_sim_minutes(5), self.sample, repeating=True)
        except (AttributeError, TypeError, RuntimeError):
            self.alarm = None
        if self.alarm is None:
            _trace("director-alarm-unavailable")

    def sample(self, alarm):
        from townwhisper_branch import current_branch
        from townwhisper_in_person import within_talking_distance
        from townwhisper_native_speech import _trace
        from townwhisper_promise_ui import game_minute
        from townwhisper_settings import get_setting

        if alarm is not self.alarm or services.current_zone() is not self.zone:
            return
        try:
            actor = services.active_sim_info()
            instance = actor.get_sim_instance() if actor is not None else None
            minute = game_minute()
            if not enabled() or not get_setting("contextual_autonomy") or instance is None:
                self.scope = None
                return
            if minute is None:
                self.alarm = None
                _trace("director-clock-unavailable")
                return
            scope = self.zone, actor.sim_id, current_branch(services)
            if scope != self.scope:
                self.scope = scope
                self.observations = ContactObservations()
            candidates = {}
            for sim in services.sim_info_manager().instanced_sims_gen():
                contact = sim.sim_info
                if sim is instance or not contact.is_human or not within_talking_distance(instance, sim):
                    continue
                tracker = contact.relationship_tracker
                friendship = tracker.get_relationship_score(actor.sim_id, track=RelationshipTrack.FRIENDSHIP_TRACK)
                if friendship < 20:
                    continue
                romance = tracker.get_relationship_score(actor.sim_id, track=RelationshipTrack.ROMANCE_TRACK)
                candidates[contact.sim_id] = (contact, (friendship, romance), contact.get_mood())
            reasons = list(self.observations.sample(minute, (
                (identifier, scores, mood) for identifier, (_, scores, mood) in sorted(candidates.items())
            )))
            for identifier, reason in reasons:
                contact = candidates[identifier][0]
                if self.launch(actor, contact, TOPICS[reason], reason):
                    break
        except (AttributeError, TypeError, ValueError, RuntimeError):
            self.alarm = None
            _trace("director-context-api-unavailable")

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
        if get_setting("contextual_autonomy"):
            director.install_alarm(zone)
        if get_setting("promises") or get_setting("invitations"):
            from townwhisper_promise_ui import install_promise_alarm
            install_promise_alarm(zone)
            from townwhisper_invitation_ui import restore_date_observers
            restore_date_observers()
        return result
    return on_load


Zone.on_loading_screen_animation_finished = register_on_load(Zone.on_loading_screen_animation_finished)
