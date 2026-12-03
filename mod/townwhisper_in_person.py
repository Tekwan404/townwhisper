import alarms
import clock
import services
from interactions.context import InteractionContext, QueueInsertStrategy
from interactions.priority import Priority
from sims4.resources import Types
from math import hypot
from time import monotonic

from townwhisper_diagnostics import log


CHAT_AFFORDANCE = 13998  # sim_Chat
TERRAIN_GO_HERE = 14410
FRIENDLY_INTRODUCTION = 26177
HAS_MET = 15803
ACTION_AFFORDANCES = {"hug": 39825, "high_five": 228605}
WAIT_SECONDS = 25
TALK_DISTANCE_SQUARED = 3.2 ** 2


def within_talking_distance(actor, recipient):
    a = actor.position
    b = recipient.position
    return abs(a.y - b.y) < 1.5 and (a.x - b.x) ** 2 + (a.z - b.z) ** 2 <= TALK_DISTANCE_SQUARED


def shared_social_group(actor, recipient):
    return next((group for group in actor.get_groups_for_sim_gen() if recipient in group), None)


def nearby_speakers(actor, primary, candidates):
    a = actor.position
    available = []
    group = shared_social_group(actor, primary)
    for candidate in candidates:
        if candidate is actor or candidate is primary or not candidate.sim_info.is_human:
            continue
        if group is not None and candidate not in group:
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


# The game uses this same timer when a social interaction updates autonomy.
# No running or queued interaction is canceled by the conversation window.
def reserve_conversation_floor(actor_info, recipient_info):
    actor, recipient = actor_info.get_sim_instance(), recipient_info.get_sim_instance()
    if actor is None or recipient is None or not within_talking_distance(actor, recipient):
        return "distance"
    for sim in (actor, recipient):
        for interaction in sim.queue:
            tuning = getattr(interaction.affordance, "guid64", None)
            if tuning == 24236:  # npc_leave_lot_now, from installed game tuning
                return "leaving"
            if getattr(interaction, "priority", None) == Priority.Critical:
                return "critical_action"
            source = getattr(getattr(interaction, "context", None), "source", None)
            if source == InteractionContext.SOURCE_PIE_MENU and tuning not in (CHAT_AFFORDANCE, FRIENDLY_INTRODUCTION):
                return "player_action"
    for sim in (actor, recipient):
        try:
            sim.autonomy_component.set_last_autonomous_action_time(to_reschedule_autonomy=True)
        except (AttributeError, TypeError, RuntimeError):
            return "autonomy_unavailable"
    return None


def route_detail(actor, recipient):
    def queue_info(sim):
        return ",".join(str(item.affordance.guid64) for item in list(sim.queue)[:12]) or "empty"

    return "actor={} [{}] target={} [{}]".format(
        actor.sim_info.sim_id, queue_info(actor), recipient.sim_info.sim_id, queue_info(recipient)
    )


def route_context(actor, **kwargs):
    return InteractionContext(actor, InteractionContext.SOURCE_SCRIPT, Priority.High,
                              insert_strategy=QueueInsertStrategy.NEXT, cancel_if_incompatible_in_queue=False,
                              **kwargs)


def queue_approach(actor, recipient):
    from objects.terrain import TerrainPoint
    from server.pick_info import PickInfo, PickType
    from sims4.math import Location, Transform, Vector3

    affordance = services.get_instance_manager(Types.INTERACTION).get(TERRAIN_GO_HERE)
    if affordance is None:
        return False
    source, destination = actor.position, recipient.position
    dx, dz = source.x - destination.x, source.z - destination.z
    offset = 1.4 / max(1.0, hypot(dx, dz))
    point = Vector3(destination.x + dx * offset, destination.y, destination.z + dz * offset)
    surface = recipient.routing_surface
    target = TerrainPoint(Location(Transform(point), surface))
    pick = PickInfo(pick_type=PickType.PICK_TERRAIN, target=target, location=point, routing_surface=surface)
    return bool(actor.push_super_affordance(affordance, target, route_context(actor, pick=pick, group_id=1)))


def start_conversation(actor_info, recipient_info, is_current, on_arrival, on_failure):
    actor = actor_info.get_sim_instance()
    recipient = recipient_info.get_sim_instance()
    manager = services.get_instance_manager(Types.INTERACTION)
    chat = manager.get(CHAT_AFFORDANCE)
    met = services.get_instance_manager(Types.RELATIONSHIP_BIT).get(HAS_MET)
    if actor is None or recipient is None or met is None:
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
    if not introduction and within_talking_distance(actor, recipient) and is_current():
        active_chat = running()
        if shared_social_group(actor, recipient) is not None or (active_chat and active_chat.social_group is not None):
            trace("ROUTE_GROUP_REUSED", "Продолжаем разговор в существующей социальной группе")
        else:
            trace("ROUTE_ARRIVED", "Собеседник уже рядом")
        on_arrival()
        return None
    if not introduction:
        if not queue_approach(actor, recipient):
            trace("ROUTE_REJECT", "Игра отклонила подход")
            on_failure("Игра не начала подход [RT-02].")
            return None
        trace("ROUTE_QUEUED", "Штатный подход добавлен в очередь")
    elif chat is None:
        on_failure("Тюнинг знакомства недоступен [RT-01].")
        return None
    elif running() is None:
        result = actor.push_super_affordance(chat, recipient, route_context(actor))
        if not result:
            trace("ROUTE_REJECT", "Игра отклонила знакомство", repr(result))
            on_failure("Игра не начала знакомство [RT-02].")
            return None
        trace("ROUTE_QUEUED", "Штатное знакомство добавлено в очередь", repr(result))

    deadline = monotonic() + WAIT_SECONDS
    group_seen = False
    greeting_sent = False

    def stop(alarm, message=None):
        alarms.cancel_alarm(alarm)
        if message:
            on_failure(message)

    def check(alarm):
        nonlocal group_seen, greeting_sent
        if not is_current():
            trace("ROUTE_STALE", "Сменился контекст разговора")
            stop(alarm)
            on_failure(None)
            return
        active = running() if introduction else None
        group = active.social_group if active is not None else None
        near = within_talking_distance(actor, recipient)
        if group is not None and not group_seen:
            group_seen = True
            trace("ROUTE_GROUP_READY", "Игра создала социальную группу")
        if near and (not introduction or tracker.has_bit(recipient_info.sim_id, met)):
            if introduction:
                trace("ROUTE_INTRO_DONE", "Игра отметила знакомство")
            trace("ROUTE_ARRIVED", "Симы подошли для разговора")
            stop(alarm)
            on_arrival()
            return
        if introduction and group is not None and near and not greeting_sent:
            greeting_sent = True
            mixer = manager.get(FRIENDLY_INTRODUCTION)
            context = InteractionContext(actor, InteractionContext.SOURCE_PIE_MENU, Priority.High,
                                         insert_strategy=QueueInsertStrategy.NEXT, cancel_if_incompatible_in_queue=False)
            candidate = next(mixer.potential_interactions(recipient, chat, active), None) if mixer else None
            result = candidate.test_and_execute(context) if candidate else None
            if result:
                trace("ROUTE_INTRO_QUEUED", "Знакомство добавлено в готовую социальную группу", repr(result))
            else:
                trace("ROUTE_REJECT", "Игра отклонила знакомство", repr(result))
                stop(alarm, "Игра не приняла анимацию знакомства [RT-06].")
                return
        if monotonic() >= deadline:
            reason = "Игра не завершила знакомство" if greeting_sent else "Игра не сблизила симов"
            trace("ROUTE_TIMEOUT", reason, "group={} near={}".format(group_seen, near))
            stop(alarm, reason + " за 25 секунд [RT-04].")

    return alarms.add_alarm_real_time(
        actor_info, clock.interval_in_real_seconds(.5), check, repeating=True, cross_zone=True,
    )
