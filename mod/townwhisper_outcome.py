import json
from uuid import UUID

from townwhisper_branch import local_data_path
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


def apply_outcome(actor, recipient, turn, weighted=False, branch=None):
    import services
    from relationships.relationship_track import RelationshipTrack
    from sims4.resources import Types

    if actor is recipient:
        return
    friendship = small_delta(turn, "friendship_delta")
    romance = small_delta(turn, "romance_delta")
    adults = are_adults(actor, recipient)
    emotion = turn.get("emotion")
    if not isinstance(emotion, str):
        emotion = None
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
    elif not claim_outcome(turn["operation_id"]):
        return
    if friendship:
        tracker.add_relationship_score(actor.sim_id, friendship, track=RelationshipTrack.FRIENDSHIP_TRACK)
    if romance:
        tracker.add_relationship_score(actor.sim_id, romance, track=RelationshipTrack.ROMANCE_TRACK)
    if moodlet:
        buff = services.get_instance_manager(Types.BUFF).get(moodlet[0])
        if buff is not None and recipient.Buffs is not None:
            recipient.Buffs.add_buff_from_op(buff, buff_reason=None, buff_source=None)
