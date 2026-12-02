import alarms
import clock
import services
from interactions.context import InteractionContext, QueueInsertStrategy
from interactions.priority import Priority
from sims4.resources import Types
from time import monotonic

from townwhisper_diagnostics import log


CHAT_AFFORDANCE = 13998  # sim_Chat
FRIENDLY_INTRODUCTION = 26177
ASK_ABOUT_DAY = 26909
HAS_MET = 15803
ACTION_AFFORDANCES = {"hug": 39825, "high_five": 228605}
WAIT_SECONDS = 25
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


def route_detail(actor, recipient):
    def queue_info(sim):
        return ",".join(str(item.affordance.guid64) for item in list(sim.queue)[:12]) or "empty"

    return "actor={} [{}] target={} [{}]".format(
        actor.sim_info.sim_id, queue_info(actor), recipient.sim_info.sim_id, queue_info(recipient)
    )


def start_conversation(actor_info, recipient_info, is_current, on_arrival, on_failure):
    actor = actor_info.get_sim_instance()
    recipient = recipient_info.get_sim_instance()
    manager = services.get_instance_manager(Types.INTERACTION)
    chat = manager.get(CHAT_AFFORDANCE)
    met = services.get_instance_manager(Types.RELATIONSHIP_BIT).get(HAS_MET)
    if actor is None or recipient is None or chat is None or met is None:
        log("ROUTE_REJECT", "Контекст разговора недоступен", "target={}".format(recipient_info.sim_id))
        on_failure("Сим ушёл с участка или тюнинг разговора недоступен [RT-01].")
        return None

    def trace(code, text, detail=""):
        log(code, text, "{} {}".format(route_detail(actor, recipient), detail).rstrip())

    def running():
        return next((item for item in actor.running_interactions_with_target_gen(recipient)
                     if item.affordance is chat), None)

    tracker = actor_info.relationship_tracker
    introduction = not tracker.has_bit(recipient_info.sim_id, met)
    active_chat = running()
    interaction = active_chat
    if introduction or active_chat is None:
        mixer_id = FRIENDLY_INTRODUCTION if introduction else ASK_ABOUT_DAY
        mixer = manager.get(mixer_id)
        context = InteractionContext(actor, InteractionContext.SOURCE_PIE_MENU, Priority.High,
                                     insert_strategy=QueueInsertStrategy.NEXT, cancel_if_incompatible_in_queue=False)
        trace("ROUTE_TRY", "Ставим знакомство" if introduction else "Ставим разговор в очередь", str(mixer_id))
        candidate = next(mixer.potential_interactions(recipient, chat, active_chat), None) if mixer else None
        result = candidate.test_and_execute(context) if candidate else None
        if not result:
            trace("ROUTE_REJECT", "Игра отклонила знакомство" if introduction else "Игра отклонила разговор",
                  repr(result))
            if introduction:
                on_failure("Игра отклонила знакомство. Попробуйте «Дружелюбно → Представиться» [RT-06].")
            else:
                on_failure("Игра отклонила разговор. Проверьте очередь и возможность подойти [RT-02].")
            return None
        interaction = result.interaction
        trace("ROUTE_INTRO_QUEUED" if introduction else "ROUTE_QUEUED",
              "Действие добавлено следующим", repr(result))
    started_at = monotonic()
    deadline = started_at + WAIT_SECONDS
    started = False

    def check(alarm):
        nonlocal started
        if not is_current():
            trace("ROUTE_STALE", "Сменился контекст разговора")
            alarms.cancel_alarm(alarm)
            on_failure(None)
            return
        active = running()
        if active is not None and not started:
            started = True
            trace("ROUTE_RUNNING", "Действие запущено")
        near = within_talking_distance(actor, recipient)
        grouped = active is not None and active.social_group is not None
        if near and (tracker.has_bit(recipient_info.sim_id, met) if introduction else grouped):
            if introduction:
                trace("ROUTE_INTRO_DONE", "Игра отметила знакомство")
            trace("ROUTE_ARRIVED", "Симы подошли для разговора")
            alarms.cancel_alarm(alarm)
            on_arrival()
        elif monotonic() - started_at >= 2 and interaction is not None and active is None and interaction not in actor.queue:
            trace("ROUTE_REJECT", "Действие исчезло из очереди")
            alarms.cancel_alarm(alarm)
            on_failure("Игра сняла разговор с очереди [RT-03].")
        elif monotonic() >= deadline:
            reason = "Симы не подошли" if started else "Очередь не запустила разговор"
            trace("ROUTE_TIMEOUT", reason)
            alarms.cancel_alarm(alarm)
            on_failure(reason + " за 25 секунд [RT-04].")

    return alarms.add_alarm_real_time(
        actor_info, clock.interval_in_real_seconds(.5), check, repeating=True, cross_zone=False,
    )
