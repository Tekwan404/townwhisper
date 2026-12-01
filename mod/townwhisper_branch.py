import json
import os
from pathlib import Path
from uuid import UUID, uuid4


def local_data_path(name):
    root = os.environ.get("LOCALAPPDATA")
    return Path(root) / "Townwhisper" / name if root else None


def resolve_branch(path, slot_id, ticks):
    if path is None or slot_id <= 0 or ticks <= 0:
        return None
    try:
        branches = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        branches = {}
    key = str(slot_id)
    previous = branches.get(key)
    if previous is not None and ticks >= previous["ticks"]:
        branch = str(UUID(previous["branch"]))
        if ticks == previous["ticks"]:
            return branch
    else:
        branch = str(uuid4())
    branches[key] = {"branch": branch, "ticks": ticks}
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(branches), encoding="utf-8")
    temp.replace(path)
    return branch


def current_branch(services):
    path = local_data_path("branches.json")
    try:
        slot = services.get_persistence_service().get_save_slot_proto_buff().slot_id
        ticks = services.game_clock_service().now().absolute_ticks()
        return resolve_branch(path, slot, ticks)
    except (AttributeError, OSError, TypeError, ValueError, KeyError):
        return None
