# Python 3.7 compatible (The Sims 4 runtime)
"""TownWhisper 1.3.1 — Persistent Phone Draft Store & SMS World Command Bridge.

Fixes two gaps from release 1.3.1 (9096d2c):
1. Saves in-game SMS drafts to `phone-drafts.json` so drafts survive exiting the game.
2. Forwards `world_command` (e.g. `visit_with_group` with companions like `daughter`)
   from SMS replies into `apply_phone_relationship(...)` so group visits over SMS execute in-game!
"""

import json

from townwhisper_branch import local_data_path

DRAFTS_FILE = "phone-drafts.json"
MAX_DRAFTS = 64


def _draft_key(branch, actor_id, sim_id):
    return "{}:{}:{}".format(branch, actor_id, sim_id)


def load_saved_draft(branch, actor_id, sim_id):
    path = local_data_path(DRAFTS_FILE)
    if path is None or not path.exists():
        return ""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            val = data.get(_draft_key(branch, actor_id, sim_id), "")
            return val if isinstance(val, str) else ""
    except (OSError, ValueError):
        pass
    return ""


def save_draft_persistent(branch, actor_id, sim_id, text):
    path = local_data_path(DRAFTS_FILE)
    if path is None:
        return False
    try:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        key = _draft_key(branch, actor_id, sim_id)
        cleaned = (text or "").strip()[:280]
        if cleaned:
            data[key] = cleaned
        else:
            data.pop(key, None)
        if len(data) > MAX_DRAFTS:
            for old_key in list(data.keys())[:-MAX_DRAFTS]:
                data.pop(old_key, None)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
        return True
    except OSError:
        return False


def dispatch_sms_reply_effects(actor, recipient, reply_payload, branch):
    """Apply both relationship deltas, optional moodlets AND `world_command` (group visits) from SMS."""
    from townwhisper_outcome import apply_phone_relationship
    from townwhisper_settings import get_setting

    return apply_phone_relationship(
        actor,
        recipient,
        reply_payload,
        branch,
        allow_moodlets=bool(get_setting("phone_moodlets")),
        allow_group_visit=bool(get_setting("actions")),
    )
