"""Invitation choices and an observed, experimental native home visit."""
import time
from uuid import uuid4

import alarms
import clock
import services
from relationships.relationship_track import RelationshipTrack

from phase0_context import collect_context
from townwhisper_branch import current_branch
from townwhisper_forms import service_request
from townwhisper_diagnostics import log
from townwhisper_native_speech import _trace
from townwhisper_outcome import are_adults
from townwhisper_settings import current, get_setting

_visit_observers = set()


def open_invitation(actor, recipient, kind, when=None, initiated_by="player", *, message=None, channel=None, on_result=None, on_error=None):
    from phase0_dialogue import CHAT_TIMEOUT_SECONDS, read_local_token, show_native_notice, sim_name, valid_token
    from townwhisper_promise_ui import ensure_scheduler, game_minute, request_due_now

    title = sim_name(recipient) + " · Townwhisper"

    def notify(text):
        show_native_notice(actor, recipient, title, text)

    def failed(text, retry=None, callback=on_error):
        if callback is not None:
            callback(text, retry)
        else:
            notify(text)

    if not get_setting("invitations"):
        log("INV_DISABLED", "Приглашения выключены")
        failed("Включите приглашения в настройках телефона [INV-01].")
        return True
    if kind == "date" and not are_adults(actor, recipient):
        log("DATE_AGE", "Свидание недоступно по возрасту")
        failed("Свидание доступно двум взрослым симам [INV-02].")
        return True
    zone, branch, token = services.current_zone(), current_branch(services), read_local_token()
    if zone is None or branch is None or not valid_token(token) or not ensure_scheduler(zone):
        failed("Приглашение сейчас недоступно. Проверьте сохранение и работу локального сервиса [INV-03].")
        return True

    def valid():
        return (current(actor, zone) and get_setting("invitations") and current_branch(services) == branch
                and services.sim_info_manager().get(recipient.sim_id) is recipient)

    def submit(delay, place):
        if not valid():
            return
        if kind == "date" and not are_adults(actor, recipient):
            failed("Свидания доступны только двум взрослым симам [INV-02].")
            return
        try:
            minute = game_minute()
            if minute is None:
                raise ValueError("Clock unavailable")
            profile = collect_context(actor, recipient, RelationshipTrack.FRIENDSHIP_TRACK,
                                      RelationshipTrack.ROMANCE_TRACK)
            mood = profile.get("mood", "").casefold()
            if mood in ("angry", "sad", "tense", "uncomfortable"):
                mood = "uncomfortable"
            elif mood in ("happy", "flirty", "playful", "confident"):
                mood = "comfortable"
            else:
                mood = "other"
            scores = profile.get("relationship", {})
            eligible = bool(actor.is_human and recipient.is_human and actor.sim_id != recipient.sim_id
                            and not recipient.is_dead
                            and (kind == "date" or actor.household is not recipient.household))
            payload = {
                "branch_id": branch, "actor_sim_id": str(actor.sim_id), "sim_id": str(recipient.sim_id),
                "operation_id": str(uuid4()), "game_minute": minute, "kind": kind,
                "when": "unspecified" if delay is None else "later" if delay else "now", "delay_minutes": delay,
                "place": place, "eligible": eligible, "adults": are_adults(actor, recipient),
                "busy": bool(recipient.career_tracker.currently_at_work), "mood": mood,
                "friendship": scores.get("friendship", 0), "romance": scores.get("romance", 0),
                "initiated_by": initiated_by,
            }
            if message is not None:
                payload["message"] = message
            if channel is not None:
                payload["channel"] = channel
        except (AttributeError, TypeError, ValueError, RuntimeError):
            _trace("invitation-context-unavailable")
            failed("Не удалось проверить, свободен ли сим [INV-07].")
            return

        def finish(result, accepted):
            reply = result["reply"]
            if result["accepted"]:
                log("INV_SCHEDULED", result.get("summary", "Встреча запланирована"),
                    "{} due={} source={}".format(kind, result["due_minute"], result.get("plan_source")))
            else:
                log("INV_DECLINED", reply)
            if accepted is not None:
                accepted()
            elif channel == "live" and reply:
                from townwhisper_native_speech import show_anchored_speech
                fallback = lambda: notify(reply)
                if (not get_setting("bubbles") or not show_anchored_speech(
                        actor, recipient.get_sim_instance(), sim_name(recipient), reply,
                        "joy" if result["accepted"] else "neutral", valid, fallback=fallback)):
                    fallback()
            else:
                notify(reply)
            if result["accepted"] and result.get("due_minute") == minute:
                request_due_now()

        def post(accepted=on_result, rejected=on_error, session=None):
            def active():
                if session is None:
                    return valid()
                return (session.branch == branch and session.scope["actor_sim_id"] == payload["actor_sim_id"]
                        and session.scope["sim_id"] == payload["sim_id"] and session.current()
                        and get_setting("invitations"))

            def finished(result):
                if result is None:
                    log("INV_ERROR", "Приглашение не отправлено")
                    failed("Сервис не подтвердил приглашение [NET-02].", post, rejected)
                else:
                    finish(result, accepted)

            if not active():
                failed("Приглашение сейчас недоступно [INV-03].", callback=rejected)
                return
            service_request(session.actor if session else actor, "/v1/invitations", payload,
                            session.token if session else token, active, finished, timeout=CHAT_TIMEOUT_SECONDS)

        if on_error is None:
            notify("Приглашение принято. Ждём ответа.")
        log("INV_ACCEPT", "Приглашение принято", kind)
        post()

    submit(when, "home" if kind == "visit" else "current_lot")
    return True


def observe_home_visit(actor, recipient, still_current, complete):
    """Use the game's default visiting situation for one directed guest."""
    from situations.situation_guest_list import (
        SituationGuestInfo, SituationGuestList, SituationInvitationPurpose,
    )

    zone = services.current_zone()
    if actor.household.home_zone_id != zone.id:
        complete("visit_unavailable", "host_away")
        return
    if actor.household is recipient.household:
        complete("visit_unavailable", "same_household")
        return
    if recipient.is_dead:
        complete("visit_unavailable", "guest_unavailable")
        return
    def arrived():
        sim = recipient.get_sim_instance()
        return sim is not None and sim.is_on_active_lot()

    if arrived():
        complete("arrived")
        return
    if recipient.career_tracker.currently_at_work:
        complete("visit_unavailable", "guest_busy")
        return

    manager = services.get_zone_situation_manager()
    visit = manager.DEFAULT_VISIT_SITUATION
    if visit is None:
        complete("visit_unavailable", "game_rejected")
        return
    guests = SituationGuestList(invite_only=True)
    guests.add_guest_info(SituationGuestInfo.construct_from_purpose(
        recipient.sim_id, visit.default_job(), SituationInvitationPurpose.INVITED))
    situation_id = manager.create_situation(visit, guest_list=guests, user_facing=False)
    if not situation_id:
        complete("visit_unavailable", "game_rejected")
        return
    log("INV_VISIT_QUEUED", "Игра приняла визит в очередь", "sim_id={} situation={}".format(recipient.sim_id, situation_id))
    deadline = time.monotonic() + 60

    def cancel_visit():
        try:
            manager.destroy_situation_by_id(situation_id)
        except (AttributeError, TypeError, RuntimeError):
            _trace("invitation-situation-cleanup-unavailable")

    def watch(alarm):
        if not still_current():
            alarms.cancel_alarm(alarm)
            _visit_observers.discard(alarm)
            if services.current_zone() is zone:
                cancel_visit()
            return
        try:
            on_lot = arrived()
        except (AttributeError, TypeError, RuntimeError):
            _trace("invitation-arrival-check-unavailable")
            on_lot = False
        if on_lot or time.monotonic() >= deadline:
            alarms.cancel_alarm(alarm)
            _visit_observers.discard(alarm)
            if on_lot:
                complete("arrived")
            else:
                cancel_visit()
                complete("visit_unavailable", "arrival_timeout")

    try:
        handle = alarms.add_alarm_real_time(actor, clock.interval_in_real_seconds(1), watch,
                                            repeating=True, cross_zone=True)
    except (AttributeError, TypeError, RuntimeError):
        handle = None
    if handle is None:
        cancel_visit()
        complete("visit_unavailable", "game_rejected")
    else:
        # The game stores alarm handles as weak references.
        _visit_observers.add(handle)


BASE_GAME_RELATIONSHIP_DATE = 0x1CF9B  # RelPanel_AskOnDate, base game adult tuning


def start_native_date(actor, recipient, place):
    """Follow the stock portrait interaction path with one selected Sim."""
    from sims4.resources import Types

    if not are_adults(actor, recipient) or recipient.is_dead or recipient.career_tracker.currently_at_work:
        return False
    zone = services.current_zone()
    if place == "home" and actor.household.home_zone_id != zone.id:
        return False
    sim = actor.get_sim_instance()
    if sim is None:
        return False
    affordance = services.get_instance_manager(Types.INTERACTION).get(BASE_GAME_RELATIONSHIP_DATE)
    if affordance is None or affordance not in sim._relation_panel_affordances:
        return False
    client = services.client_manager().get_client_by_household_id(actor.household.id)
    if client is None:
        return False
    context = client.create_interaction_context(sim, target_sim_id=recipient.sim_id)
    for candidate in affordance.potential_interactions(sim, context, picked_item_ids={recipient.sim_id}):
        if candidate.affordance is affordance:
            return bool(candidate.test_and_execute(context))
    return False
