# Python 3.7 compatible (The Sims 4 runtime)
"""Persistent Phone Draft Store & SMS World Command Bridge."""

import json

DRAFTS_FILE = "phone-drafts.json"
MAX_DRAFTS = 64
MAX_DRAFT_LENGTH = 500


def _local_data_path(name):
    try:
        import townwhisper_branch
        fn = getattr(townwhisper_branch, "local_data_path", None)
        return fn(name) if fn is not None else None
    except Exception:
        return None


def _draft_key(branch, actor_id, sim_id):
    return "{}:{}:{}".format(branch, actor_id, sim_id)


def _read_all_drafts():
    path = _local_data_path(DRAFTS_FILE)
    if path is None or not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def load_saved_draft(branch, actor_id, sim_id):
    if not branch or actor_id is None or sim_id is None:
        return ""
    val = _read_all_drafts().get(_draft_key(branch, actor_id, sim_id), "")
    return val if isinstance(val, str) else ""


def saved_drafts_for_actor(branch, actor_id):
    if not branch or actor_id is None:
        return {}
    prefix = "{}:{}:".format(branch, actor_id)
    found = {}
    for key, val in _read_all_drafts().items():
        if isinstance(key, str) and key.startswith(prefix) and isinstance(val, str) and val.strip():
            sim_str = key[len(prefix):]
            if sim_str.isascii() and sim_str.isdecimal():
                found[int(sim_str)] = val
    return found


def save_draft_persistent(branch, actor_id, sim_id, text):
    if not branch or actor_id is None or sim_id is None:
        return False
    path = _local_data_path(DRAFTS_FILE)
    if path is None:
        return False
    try:
        data = _read_all_drafts()
        key = _draft_key(branch, actor_id, sim_id)
        cleaned = (text or "").strip()[:MAX_DRAFT_LENGTH]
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
    """Apply relationship deltas, optional moodlets, and `world_command` from SMS."""
    from townwhisper_outcome import apply_phone_relationship
    from townwhisper_settings import get_setting

    if isinstance(reply_payload.get("world_command"), dict) or reply_payload.get("emotion"):
        return apply_phone_relationship(
            actor,
            recipient,
            reply_payload,
            branch,
            allow_moodlets=bool(get_setting("phone_moodlets")),
            allow_group_visit=bool(get_setting("actions")),
        )
    return apply_phone_relationship(actor, recipient, reply_payload, branch)
