"""Invitation choices and an observed, experimental native home visit."""
import time
from uuid import uuid4

import alarms
import clock
import services
from relationships.relationship_track import RelationshipTrack

from phase0_context import collect_context
from townwhisper_branch import current_branch
from townwhisper_forms import confirm, service_request, text_form
from townwhisper_native_speech import _trace
from townwhisper_outcome import are_adults
from townwhisper_settings import current, get_setting


INVITATION_PHRASES = {
    "приходи в гости": "visit", "приходи ко мне в гости": "visit", "come over": "visit",
    "пойдём на свидание": "date", "пойдем на свидание": "date", "let's go on a date": "date",
}


def parse_invitation(prompt):
    phrase = prompt.casefold().strip(" .!?")
    for suffix in (" позже", " later"):
        if phrase.endswith(suffix):
            return INVITATION_PHRASES.get(phrase[:-len(suffix)]), "later"
    return INVITATION_PHRASES.get(phrase), "now"


def open_invitation(actor, recipient, kind, when=None, initiated_by="player"):
    from phase0_dialogue import read_local_token, show_native_notice, sim_name, valid_token
    from townwhisper_promise_ui import ensure_scheduler, game_minute, request_due_now

    title = sim_name(recipient) + " · Townwhisper"

    def notify(text):
        show_native_notice(actor, recipient, title, text)

    if not get_setting("invitations"):
        notify("Включите экспериментальные приглашения в дополнительных настройках.")
        return True
    if kind == "date" and not are_adults(actor, recipient):
        notify("Свидания доступны только двум взрослым симам. Можно позвать в гости.")
        return True
    zone, branch, token = services.current_zone(), current_branch(services), read_local_token()
    if zone is None or branch is None or not valid_token(token) or not ensure_scheduler(zone):
        notify("Приглашение сейчас недоступно. Проверьте сохранение и работу локального сервиса.")
        return True

    def valid():
        return (current(actor, zone) and get_setting("invitations") and current_branch(services) == branch
                and services.sim_info_manager().get(recipient.sim_id) is recipient)

    def submit(delay, place):
        if not valid():
            return
        if kind == "date" and not are_adults(actor, recipient):
            notify("Свидания доступны только двум взрослым симам.")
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
                "operation_id": str(uuid4()), "game_minute": minute, "kind": kind, "when": delay,
                "place": place, "eligible": eligible, "adults": are_adults(actor, recipient),
                "busy": bool(recipient.career_tracker.currently_at_work), "mood": mood,
                "friendship": scores.get("friendship", 0), "romance": scores.get("romance", 0),
                "initiated_by": initiated_by,
            }
        except (AttributeError, TypeError, ValueError, RuntimeError):
            _trace("invitation-context-unavailable")
            notify("Не удалось проверить, свободен ли сим.")
            return

        def finished(result):
            if result is None:
                notify("Не удалось отправить приглашение. Попробуйте ещё раз.")
                return
            reply = result["reply"]
            if kind == "date" and result["accepted"]:
                reply += " Место встречи подтвердим в окне игры."
            notify(reply)
            if result["accepted"] and delay == "now":
                request_due_now()

        service_request(actor, "/v1/invitations", payload, token, valid, finished)

    if initiated_by == "sim":
        confirm(actor, title, "Можно зайти к тебе через час?", "Договорились",
                lambda: submit("later", "home"))
    elif when is not None:
        submit(when, "home" if kind == "visit" else "current_lot")
    else:
        def choose(values):
            choice = values["choice"]
            options = {"1": ("now", "home"), "2": ("later", "home")}
            if kind == "date":
                options.update({"3": ("now", "current_lot"), "4": ("later", "current_lot")})
            if choice in options:
                submit(*options[choice])
            elif valid():
                notify("Выберите один из вариантов приглашения.")

        note = "1 — сейчас дома. 2 — дома через час."
        if kind == "date":
            note += "\n3 — сейчас на этом участке. 4 — здесь через час. Место подтвердите в окне игры."
        text_form(actor, "В гости · Townwhisper" if kind == "visit" else "Свидание · Townwhisper",
                  note, (("choice", 1, "Время и место"),), choose,
                  button="Пригласить", portrait=recipient)
    return True


def observe_home_visit(actor, recipient, still_current, complete):
    """Use the game's default visiting situation for one directed guest."""
    from situations.situation_guest_list import (
        SituationGuestInfo, SituationGuestList, SituationInvitationPurpose,
    )

    zone = services.current_zone()
    if (actor.household.home_zone_id != zone.id or actor.household is recipient.household
            or recipient.career_tracker.currently_at_work):
        return False
    manager = services.get_zone_situation_manager()
    visit = manager.DEFAULT_VISIT_SITUATION
    if visit is None:
        return False

    def arrived():
        sim = recipient.get_sim_instance()
        return sim is not None and sim.is_on_active_lot()

    guests = SituationGuestList(invite_only=True)
    guests.add_guest_info(SituationGuestInfo.construct_from_purpose(
        recipient.sim_id, visit.default_job(), SituationInvitationPurpose.INVITED))
    situation_id = manager.create_situation(visit, guest_list=guests, user_facing=False)
    if not situation_id:
        return False
    deadline = time.monotonic() + 60

    def watch(alarm):
        if not still_current():
            alarms.cancel_alarm(alarm)
            if services.current_zone() is zone:
                manager.destroy_situation_by_id(situation_id)
            return
        try:
            on_lot = arrived()
        except (AttributeError, TypeError, RuntimeError):
            _trace("invitation-arrival-check-unavailable")
            on_lot = False
        if on_lot or time.monotonic() >= deadline:
            alarms.cancel_alarm(alarm)
            if not on_lot:
                manager.destroy_situation_by_id(situation_id)
            complete("arrived" if on_lot else "visit_unavailable")

    handle = alarms.add_alarm_real_time(actor, clock.interval_in_real_seconds(1), watch,
                                        repeating=True, cross_zone=False)
    if handle is None:
        manager.destroy_situation_by_id(situation_id)
        return False
    return True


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
