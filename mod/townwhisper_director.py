# Python 3.7 compatible (The Sims 4 runtime)
"""TownWhisper v3.0 — Trait-Aware, Need-Aware Autonomous Conversation Director."""

import time

import services
import zone
from event_testing.test_events import TestEvent
from relationships.relationship_track import RelationshipTrack
from sims.sim import Sim

from townwhisper_diagnostics import log
from townwhisper_director_rules import (
    TOPICS,
    ContactObservations,
    InitiativeBudget,
    greeting,
    trait_initiative_factor,
)
from townwhisper_settings import get_setting


def enabled():
    return get_setting("autonomy")


def show_initiative_settings(actor):
    from townwhisper_settings import show_options

    return show_options(actor)


def _sim_trait_names(sim_info):
    try:
        tracker = getattr(sim_info, "trait_tracker", None)
        traits = getattr(tracker, "personality_traits", ()) if tracker is not None else ()
        return [getattr(t, "__name__", "") for t in traits]
    except Exception:
        return []


def _has_low_need(sim_info):
    try:
        if sim_info.get_sim_instance() is None:
            return False
        from sims4.resources import Types

        stat_mgr = services.get_instance_manager(Types.STATISTIC)
        for tid in (16654, 16656):  # energy, hunger
            tuning = stat_mgr.get(tid)
            if tuning is None:
                continue
            stat = sim_info.get_statistic(tuning, add=False)
            if stat is not None and float(stat.get_value()) <= -48.0:
                return True
    except Exception:
        pass
    return False


def _within_talking_distance(a_inst, b_inst, max_dist_sq=64.0):
    try:
        pa, pb = a_inst.position, b_inst.position
        dx = pa.x - pb.x
        dz = pa.z - pb.z
        return (dx * dx + dz * dz) <= max_dist_sq
    except Exception:
        return False


class ConversationDirector:
    def __init__(self):
        self.budget = InitiativeBudget(cooldown=120, limit=4, window=3600)
        self.observations = ContactObservations()
        self._alarm = None

    def handle_event(self, sim_info, event, resolver):
        if not enabled():
            return
        interaction = getattr(resolver, "interaction", None)
        if interaction is None:
            get_arg = getattr(resolver, "get_resolved_arg", None)
            interaction = get_arg("interaction") if get_arg is not None else None
        if interaction is None or not getattr(interaction, "is_social", False):
            return
        actor_inst = getattr(interaction, "sim", None)
        target_inst = getattr(interaction, "target", None)
        if not isinstance(actor_inst, Sim) or not isinstance(target_inst, Sim):
            return

        active = services.active_sim_info()
        if active is None:
            return
        a_info, t_info = actor_inst.sim_info, target_inst.sim_info
        if active is a_info:
            contact = t_info
        elif active is t_info:
            contact = a_info
        else:
            return
        if not getattr(contact, "is_human", True):
            return

        tracker = contact.relationship_tracker
        fr = float(tracker.get_relationship_score(active.sim_id, track=RelationshipTrack.FRIENDSHIP_TRACK))
        ro = float(tracker.get_relationship_score(active.sim_id, track=RelationshipTrack.ROMANCE_TRACK))
        seed = greeting(getattr(active, "first_name", ""), fr, ro)
        if seed:
            self.launch(active, contact, seed, "social_completed")

    def launch(self, actor, contact, text, reason):
        limit = get_setting("autonomy_limit")
        cooldown = get_setting("autonomy_cooldown") or 120
        factor = trait_initiative_factor(_sim_trait_names(contact))
        if not self.budget.allow(time.monotonic(), contact.sim_id, limit=limit, cooldown=cooldown, trait_factor=factor):
            return False
        ok = False
        try:
            if reason in ("new_day", "late_night_text") and get_setting("phone_initiative"):
                from townwhisper_thread import start_incoming
                ok = bool(start_incoming(actor, contact, text))
            else:
                ok = bool(self.notify(actor, contact, text))
        except Exception as err:
            log("DIRECTOR_ERROR", "Сбой запуска автономной реплики", type(err).__name__)
            ok = False
        if not ok:
            self.budget.rollback()
        return ok

    def install_alarm(self, current_zone):
        import alarms
        import clock

        if self._alarm is not None:
            try:
                alarms.cancel_alarm(self._alarm)
            except Exception:
                pass
            self._alarm = None
        if current_zone is None:
            return
        self._alarm = alarms.add_alarm(
            self,
            clock.interval_in_sim_minutes(5),
            self.sample,
            repeating=True,
        )

    def sample(self, _alarm):
        if not (enabled() and get_setting("contextual_autonomy")):
            return
        active = services.active_sim_info()
        if active is None:
            return
        active_inst = active.get_sim_instance()
        if active_inst is None:
            return

        now_min = int(services.game_clock_service().now().absolute_minutes())
        nearby_contacts = []
        by_id = {}
        for sim in services.sim_info_manager().instanced_sims_gen():
            info = sim.sim_info
            if info is active or not getattr(info, "is_human", True):
                continue
            if not _within_talking_distance(active_inst, sim):
                continue
            tracker = info.relationship_tracker
            fr = float(tracker.get_relationship_score(active.sim_id, track=RelationshipTrack.FRIENDSHIP_TRACK))
            if fr < 15:
                continue
            ro = float(tracker.get_relationship_score(active.sim_id, track=RelationshipTrack.ROMANCE_TRACK))
            mood = getattr(info.get_mood(), "__name__", "")
            extra = {"low_need": _has_low_need(info)}
            nearby_contacts.append((info.sim_id, fr, ro, mood, extra))
            by_id[info.sim_id] = info

        pick = self.observations.sample(now_min, nearby_contacts)
        if not pick:
            return
        cid, reason = pick
        contact = by_id.get(cid)
        if contact is not None:
            self.launch(active, contact, TOPICS.get(reason, TOPICS["first_message"]), reason)

    def notify(self, actor, contact, text):
        import phase0_dialogue
        return phase0_dialogue.start_autonomous_chat(actor, contact, text)


director = ConversationDirector()


def _install_zone_hooks(original):
    def wrapper(self, *args, **kwargs):
        result = original(self, *args, **kwargs)
        try:
            services.get_event_manager().register_single_event(director, TestEvent.InteractionComplete)
            if get_setting("contextual_autonomy"):
                director.install_alarm(services.current_zone())
            if get_setting("promises") or get_setting("invitations"):
                from townwhisper_promise_ui import install_promise_alarm
                install_promise_alarm(services.current_zone())
        except Exception as err:
            log("DIRECTOR_INIT_ERROR", "Ошибка инициализации режиссёра", type(err).__name__)
        return result

    return wrapper


zone.Zone.on_loading_screen_animation_finished = _install_zone_hooks(
    zone.Zone.on_loading_screen_animation_finished
)
