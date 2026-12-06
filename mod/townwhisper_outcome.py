# Python 3.7 compatible (The Sims 4 runtime)
import json
from uuid import UUID

from townwhisper_branch import local_data_path
from townwhisper_diagnostics import log
from townwhisper_ids import MOODLETS


ADULT_AGES = {"YOUNGADULT", "YOUNG_ADULT", "ADULT", "ELDER"}
MAX_RECORDED = 512

GESTURE_ACTION_MAP = {
    "hug": "hug",
    "comfort": "hug",
    "high_five": "high_five",
    "joke": "high_five",
}


def claim_outcome(operation_id):
    path = local_data_path("applied-outcomes.json")
    if path is None:
        return False
    try:
        key = str(UUID(operation_id))
        try:
            keys = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            keys = []
        if not isinstance(keys, list) or key in keys:
            return False
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps([*keys[-(MAX_RECORDED - 1):], key]), encoding="utf-8")
        tmp.replace(path)
        return True
    except (OSError, ValueError, TypeError):
        return False


def clamped_delta(turn, field, bound=5):
    value = turn.get(field)
    return value if type(value) is int and -bound <= value <= bound else 0


def small_delta(turn, field):
    return clamped_delta(turn, field, bound=5)


def are_adults(*participants):
    return all(getattr(getattr(sim, "age", None), "name", "") in ADULT_AGES for sim in participants)


_last_world_outcome = None


_WORLD_STATUS_LABELS = {
    "queued": "Действие: В очереди",
    "started": "Действие: Запущено",
    "fulfilled": "Действие: Выполнено",
    "unfulfilled": "Действие: Не завершено",
    "rejected": "Действие: Отклонено",
}


def _emit_speech_meta(actor, thought="", world_status=""):
    if not thought and not world_status:
        return
    try:
        from townwhisper_native_speech import send_widget_frame
        from townwhisper_settings import current
        from townwhisper_speech_wire import HUD_DIALOGUE_PREFIX, encode_hud
        import services

        zone = services.current_zone()
        if actor is None or zone is None:
            return
        status_label = _WORLD_STATUS_LABELS.get(world_status, world_status or "")
        safe_thought = " ".join(str(thought or "").replace("|", " ").split())[:180]
        frame = encode_hud(HUD_DIALOGUE_PREFIX, "speech_meta", safe_thought, status_label[:64])
        send_widget_frame(actor, frame, lambda: current(actor, zone), HUD_DIALOGUE_PREFIX)
    except Exception:
        pass


def last_world_outcome():
    return _last_world_outcome


def apply_outcome(actor, recipient, turn, weighted=False, branch=None, actions=False):
    global _last_world_outcome
    if actor is recipient:
        return None
    raw_action = turn.get("action") if actions else None
    gesture = GESTURE_ACTION_MAP.get(raw_action)
    world_cmd = turn.get("world_command") if actions else None
    friendship = clamped_delta(turn, "friendship_delta", bound=5)
    romance = clamped_delta(turn, "romance_delta", bound=5)
    emotion = turn.get("emotion")
    emotion = emotion if isinstance(emotion, str) else None
    intensity = turn.get("emotion_intensity", 1)
    intensity = intensity if type(intensity) is int and 1 <= intensity <= 3 else 1

    if not (gesture or world_cmd or friendship or romance or emotion in MOODLETS) or not claim_outcome(turn["operation_id"]):
        return None

    action_status = None
    _last_world_outcome = None
    if isinstance(world_cmd, dict):
        from townwhisper_world_actions import dispatch_world_command_detail

        detail = dispatch_world_command_detail(actor, recipient, world_cmd)
        _last_world_outcome = detail
        if detail is not None:
            action_status = "queued" if detail["status"] in ("queued", "started") else "rejected"
    elif gesture:
        from townwhisper_in_person import try_speech_action

        ok = try_speech_action(gesture, recipient.get_sim_instance(), actor.get_sim_instance())
        if not ok:
            return "rejected"
        action_status = "queued"

    try:
        apply_relationship_effects(
            actor, recipient, turn, friendship, romance, emotion, weighted, branch, intensity=intensity
        )
    except (AttributeError, TypeError, ValueError, RuntimeError) as error:
        log("OUTCOME_ERROR", "Не удалось применить последствия реплики", type(error).__name__)
    thought = turn.get("thought") or ""
    if thought or action_status:
        _emit_speech_meta(actor, thought=thought, world_status=action_status or "")
    return action_status


def apply_phone_relationship(actor, recipient, turn, branch, allow_moodlets=False, allow_group_visit=True):
    global _last_world_outcome
    from relationships.relationship_track import RelationshipTrack

    friendship = clamped_delta(turn, "friendship_delta", bound=5)
    romance = clamped_delta(turn, "romance_delta", bound=5)
    emotion = turn.get("emotion") if allow_moodlets else None
    intensity = turn.get("emotion_intensity", 1)
    phone_emotion = emotion if (allow_moodlets and isinstance(intensity, int) and intensity >= 2) else None
    world_cmd = turn.get("world_command") if allow_group_visit else None
    has_group_visit = isinstance(world_cmd, dict) and world_cmd.get("intent") == "visit_with_group"

    if actor is recipient or branch is None or not (friendship or romance or phone_emotion or has_group_visit):
        return None
    if not claim_outcome(turn["operation_id"]):
        return None

    _last_world_outcome = None
    if has_group_visit:
        from townwhisper_world_actions import dispatch_world_command_detail
        _last_world_outcome = dispatch_world_command_detail(actor, recipient, world_cmd)

    tracker = recipient.relationship_tracker
    tracks = RelationshipTrack.FRIENDSHIP_TRACK, RelationshipTrack.ROMANCE_TRACK
    before = tuple(tracker.get_relationship_score(actor.sim_id, track=track) for track in tracks)
    apply_relationship_effects(
        actor,
        recipient,
        {"operation_id": turn["operation_id"], "importance": turn.get("importance")},
        friendship,
        romance,
        phone_emotion,
        False,
        branch,
        intensity=intensity if isinstance(intensity, int) else 1,
    )
    return tuple(
        tracker.get_relationship_score(actor.sim_id, track=track) - score
        for track, score in zip(tracks, before)
    )


def apply_relationship_effects(actor, recipient, turn, friendship, romance, emotion, weighted, branch, intensity=1):
    import services
    from relationships.relationship_track import RelationshipTrack
    from sims4.resources import Types

    adults = are_adults(actor, recipient)
    moodlet = MOODLETS.get(emotion) if emotion != "flirt" or adults else None
    tracker = recipient.relationship_tracker
    if not adults or (
        romance and tracker.get_relationship_score(actor.sim_id, track=RelationshipTrack.ROMANCE_TRACK) <= 0
    ):
        romance = 0
    if emotion == "flirt" and not adults:
        friendship = 0
    if not (friendship or romance or moodlet):
        return
    if weighted:
        from townwhisper_weight import reserve_effect

        day = int(services.game_clock_service().now().absolute_days())
        amounts = reserve_effect(
            local_data_path("weighted-outcomes.json"),
            branch,
            day,
            (actor.sim_id, recipient.sim_id),
            turn["operation_id"],
            friendship,
            romance,
            turn.get("importance"),
            emotion,
        )
        if amounts is None:
            return
        friendship, romance = amounts
    if friendship:
        tracker.add_relationship_score(actor.sim_id, friendship, track=RelationshipTrack.FRIENDSHIP_TRACK)
    if romance:
        tracker.add_relationship_score(actor.sim_id, romance, track=RelationshipTrack.ROMANCE_TRACK)
    if moodlet:
        buff = services.get_instance_manager(Types.BUFF).get(moodlet[0])
        if buff is not None and recipient.Buffs is not None:
            recipient.Buffs.add_buff_from_op(buff, buff_reason=None, buff_source=None)
