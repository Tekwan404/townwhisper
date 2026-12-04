import json
from uuid import UUID

from townwhisper_branch import local_data_path
from townwhisper_diagnostics import log
from townwhisper_ids import MOODLETS


ADULT_AGES = {"YOUNGADULT", "YOUNG_ADULT", "ADULT", "ELDER"}
MAX_RECORDED = 512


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


def small_delta(turn, field):
    value = turn.get(field)
    return value if type(value) is int and -2 <= value <= 2 else 0


def are_adults(*participants):
    return all(getattr(getattr(sim, "age", None), "name", "") in ADULT_AGES for sim in participants)


def apply_outcome(actor, recipient, turn, weighted=False, branch=None, actions=False):
    if actor is recipient:
        return None
    action = turn.get("action") if actions else None
    if action not in ("hug", "high_five"):
        action = None
    friendship, romance = (small_delta(turn, field) for field in ("friendship_delta", "romance_delta"))
    emotion = turn.get("emotion")
    emotion = emotion if isinstance(emotion, str) else None
    if not (action or friendship or romance or emotion in MOODLETS) or not claim_outcome(turn["operation_id"]):
        return None

    if action:
        from townwhisper_in_person import try_speech_action

        if not try_speech_action(action, recipient.get_sim_instance(), actor.get_sim_instance()):
            return "rejected"

    try:
        apply_relationship_effects(actor, recipient, turn, friendship, romance, emotion, weighted, branch)
    except (AttributeError, TypeError, ValueError, RuntimeError) as error:
        log("OUTCOME_ERROR", "Не удалось применить последствия реплики", type(error).__name__)
    return "queued" if action else None



def apply_phone_relationship(actor, recipient, turn, branch):
    from relationships.relationship_track import RelationshipTrack

    friendship, romance = (small_delta(turn, field) for field in ("friendship_delta", "romance_delta"))
    if actor is recipient or branch is None or not (friendship or romance) or not claim_outcome(turn["operation_id"]):
        return None

    # SMS may affect relationship tracks. It never queues a gesture or adds a moodlet.
    tracker = recipient.relationship_tracker
    tracks = RelationshipTrack.FRIENDSHIP_TRACK, RelationshipTrack.ROMANCE_TRACK
    before = tuple(tracker.get_relationship_score(actor.sim_id, track=track) for track in tracks)
    apply_relationship_effects(actor, recipient, {"operation_id": turn["operation_id"]},
                               friendship, romance, None, True, branch)
    return tuple(tracker.get_relationship_score(actor.sim_id, track=track) - score
                 for track, score in zip(tracks, before))


def apply_relationship_effects(actor, recipient, turn, friendship, romance, emotion, weighted, branch):
    import services
    from relationships.relationship_track import RelationshipTrack
    from sims4.resources import Types

    adults = are_adults(actor, recipient)
    moodlet = MOODLETS.get(emotion) if emotion != "flirt" or adults else None
    tracker = recipient.relationship_tracker
    if not adults or (romance and tracker.get_relationship_score(actor.sim_id, track=RelationshipTrack.ROMANCE_TRACK) <= 0):
        romance = 0
    if emotion == "flirt" and not adults:
        friendship = 0
    if not (friendship or romance or moodlet):
        return
    if weighted:
        from townwhisper_weight import reserve_effect

        day = int(services.game_clock_service().now().absolute_days())
        amounts = reserve_effect(local_data_path("weighted-outcomes.json"), branch, day,
                                 (actor.sim_id, recipient.sim_id), turn["operation_id"],
                                 friendship, romance, turn.get("importance"), emotion)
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
