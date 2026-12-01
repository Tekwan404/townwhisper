import alarms
import clock
import services
from interactions.context import InteractionContext
from interactions.priority import Priority
from sims4.resources import Types
from time import monotonic


CHAT_AFFORDANCE = 13998  # sim_Chat
ACTION_AFFORDANCES = {"hug": 39825, "high_five": 228605}
WAIT_SECONDS = 90
TALK_DISTANCE_SQUARED = 3.2 ** 2


def within_talking_distance(actor, recipient):
    a = actor.position
    b = recipient.position
    return abs(a.y - b.y) < 1.5 and (a.x - b.x) ** 2 + (a.z - b.z) ** 2 <= TALK_DISTANCE_SQUARED


def nearby_speakers(actor, primary, candidates):
    a = actor.position
    available = []
    for candidate in candidates:
        if candidate is actor or candidate is primary or not candidate.sim_info.is_human:
            continue
        if within_talking_distance(actor, candidate):
            b = candidate.position
            available.append(((a.x - b.x) ** 2 + (a.z - b.z) ** 2, candidate.sim_info.sim_id, candidate.sim_info))
    available.sort(key=lambda item: item[:2])
    return [primary.sim_info] + [item[2] for item in available[:2]]


def try_speech_action(action, speaker, listener):
    tuning_id = ACTION_AFFORDANCES.get(action)
    if tuning_id is None or speaker is None or listener is None or speaker is listener:
        return False
    try:
        manager = services.get_instance_manager(Types.INTERACTION)
        affordance = manager.get(tuning_id)
        if affordance is None or not within_talking_distance(speaker, listener):
            return False
        context = InteractionContext(speaker, InteractionContext.SOURCE_SCRIPT, Priority.Low)
        return bool(speaker.push_super_affordance(affordance, listener, context))
    except (AttributeError, TypeError, ValueError, RuntimeError):
        return False


def start_conversation(actor_info, recipient_info, is_current, on_arrival, on_failure):
    actor = actor_info.get_sim_instance()
    recipient = recipient_info.get_sim_instance()
    chat = services.get_instance_manager(Types.INTERACTION).get(CHAT_AFFORDANCE)
    if actor is None or recipient is None or chat is None:
        return None

    def active_chat():
        return any(interaction.affordance is chat and interaction.social_group is not None
                   for interaction in recipient.running_interactions_with_target_gen(actor))

    if not active_chat():
        context = InteractionContext(recipient, InteractionContext.SOURCE_SCRIPT, Priority.High)
        if not recipient.push_super_affordance(chat, actor, context):
            return None
    deadline = monotonic() + WAIT_SECONDS

    def check(alarm):
        if not is_current():
            alarms.cancel_alarm(alarm)
        elif active_chat() and within_talking_distance(actor, recipient):
            alarms.cancel_alarm(alarm)
            on_arrival()
        elif monotonic() >= deadline:
            alarms.cancel_alarm(alarm)
            on_failure()

    return alarms.add_alarm_real_time(
        actor_info, clock.interval_in_real_seconds(.5), check, repeating=True, cross_zone=False,
    )
