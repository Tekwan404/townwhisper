"""Relationship effect policy for an unordered pair and a single Sim day."""
import json
from math import ceil
from uuid import UUID

DAILY_LIMIT = 12
BOOSTING_EMOTIONS = {
    1: {"joy", "flirt", "surprise"},
    -1: {"anger", "sadness", "fear", "embarrassment"},
}


def weighted_delta(base, importance, emotion, repeats):
    if not base:
        return 0
    sign = 1 if base > 0 else -1
    importance = importance if type(importance) is int and 0 <= importance <= 3 else 0
    strength = abs(base) + importance + int(emotion in BOOSTING_EMOTIONS[sign])
    return sign * ceil(strength / (repeats + 1))


def reserve_effect(path, branch, day, pair, operation, friendship, romance, importance, emotion):
    if path is None or branch is None or day < 0:
        return None
    try:
        operation = str(UUID(operation))
        state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        branch_state = state.get(branch, {})
        if branch_state.get("day") != day:
            branch_state = {"day": day, "pairs": {}, "operations": []}
        if operation in branch_state["operations"]:
            return None
        key = ":".join(str(sim_id) for sim_id in sorted(pair))
        repeats, used = branch_state["pairs"].get(key, (0, 0))
        amounts = []
        for base in (friendship, romance):
            delta = weighted_delta(base, importance, emotion, repeats)
            amount = min(abs(delta), DAILY_LIMIT - used)
            amounts.append(-amount if delta < 0 else amount)
            used += amount
        branch_state["operations"].append(operation)
        branch_state["pairs"][key] = (repeats + int(bool(friendship or romance)), used)
        state[branch] = branch_state
        path.parent.mkdir(parents=True, exist_ok=True)
        pending = path.with_suffix(".tmp")
        pending.write_text(json.dumps(state), encoding="utf-8")
        pending.replace(path)
        return amounts
    except (OSError, ValueError, TypeError, AttributeError, KeyError):
        return None
