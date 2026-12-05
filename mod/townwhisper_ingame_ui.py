# Python 3.7 compatible (The Sims 4 runtime)
"""TownWhisper 1.3.1 — Native In-Game UI Controller (Scaleform HUD, Zero Browser Required).

Drives all native in-game Scaleform panels directly inside The Sims 4:
- TownFeed Social Network (`townwhisper.feed`)
- Interactive Relationship & Gossip Tree (`townwhisper.tree`)
- Full Sim Customizer: presets, sliders, habits, goals, story (`townwhisper.sim_profile`)
- Co-op Multiplayer Rooms with background heartbeat/sync & shared branch (`townwhisper.coop`)
- Live UI / Bubble Timer / Dialogue Size / HUD Position Config (`townwhisper.ui_config`)
"""

import json
import threading
from urllib.request import Request, urlopen

import alarms
import clock
import services
import sims4.commands

from townwhisper_branch import local_data_path
from townwhisper_diagnostics import log
from townwhisper_native_speech import send_widget_frame
from townwhisper_settings import get_setting, load_settings, save_setting
from townwhisper_speech_wire import HUD_DIALOGUE_PREFIX, encode_hud

_coop_state = {
    "room_id": None,
    "invite_code": None,
    "shared_branch_id": None,
    "player_id": None,
    "alarm": None,
    "last_msg_id": None,
    "last_invite_id": None,
}


def _server_base():
    path = local_data_path("server-url.txt")
    if path is not None and path.exists():
        try:
            url = path.read_text(encoding="utf-8").strip().rstrip("/")
            if url:
                return url
        except OSError:
            pass
    return "http://127.0.0.1:8765"


def _local_token():
    path = local_data_path("token.txt")
    if path is not None and path.exists():
        try:
            return path.read_text(encoding="utf-8").strip()
        except OSError:
            pass
    return ""


def _http_json(method, path, payload=None, timeout=15):
    url = _server_base() + path
    headers = {"Authorization": "Bearer " + _local_token(), "Content-Type": "application/json"}
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    req = Request(url, data=data, headers=headers, method=method)
    with urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read(65536).decode("utf-8"))


def active_coop_branch_id(default_branch):
    """If the player is in an active Co-op room, route TownFeed/gossip/memory to the shared branch."""
    return _coop_state.get("shared_branch_id") or default_branch


def _decode_hex_utf16(hex_str):
    try:
        return bytes.fromhex(hex_str).decode("utf-16-be").strip()
    except Exception:
        return ""


def _run_async(fn):
    thread = threading.Thread(target=fn, daemon=True)
    thread.start()


def _send_hud(actor, kind, *fields):
    zone = services.current_zone()
    if actor is None or zone is None:
        return False

    def valid():
        return services.current_zone() is zone and services.active_sim_info() is actor

    frame = encode_hud(HUD_DIALOGUE_PREFIX, kind, *[str(f) for f in fields])
    return send_widget_frame(actor, frame, valid, HUD_DIALOGUE_PREFIX)


def _current_branch_str():
    from townwhisper_branch import current_branch
    br = current_branch(services)
    return str(active_coop_branch_id(br)) if br else ""


# ==================== 1. IN-GAME UI CONFIG & BUBBLE TIMERS ====================
def broadcast_ui_config(actor=None):
    """Immediately push current dialogue size, bubble timer, font scale, opacity & HUD position to Scaleform."""
    actor = actor or services.active_sim_info()
    if actor is None:
        return False
    s = load_settings()
    return _send_hud(
        actor,
        "ui_config_v1",
        s["phone_theme"],
        s["dialogue_size"],
        s["bubble_duration_mode"],
        s["bubble_duration_sec"],
        s["font_scale"],
        s["bubble_opacity"],
        s["hud_position"],
        s["effects_mode"],
        "1" if s["show_thoughts"] else "0",
    )


@sims4.commands.Command("townwhisper.ui_config", command_type=sims4.commands.CommandType.Live)
def cmd_ui_config(action: str = "open", key: str = "", value: str = "", _connection=None):
    actor = services.active_sim_info()
    if actor is None:
        return
    if action == "set" and key:
        parsed = value
        if key in ("bubble_duration_sec", "font_scale", "bubble_opacity") and value.isdigit():
            parsed = int(value)
        elif key == "show_thoughts":
            parsed = value in ("1", "true", "True")
        if save_setting(key, parsed):
            broadcast_ui_config(actor)
            log("UI_CONFIG_SAVED", "Обновлена настройка интерфейса в игре", key)
        return
    broadcast_ui_config(actor)


# ==================== 2. IN-GAME RELATIONSHIP & GOSSIP TREE ====================
@sims4.commands.Command("townwhisper.tree", command_type=sims4.commands.CommandType.Live)
def cmd_tree(filter_mode: str = "all", _connection=None):
    actor = services.active_sim_info()
    if actor is None:
        return
    from relationships.relationship_track import RelationshipTrack

    nodes = []
    for sim_info in services.sim_info_manager().get_all():
        if sim_info is actor or not getattr(sim_info, "is_human", True):
            continue
        tracker = getattr(sim_info, "relationship_tracker", None)
        if tracker is None:
            continue
        try:
            fr = round(float(tracker.get_relationship_score(actor.sim_id, track=RelationshipTrack.FRIENDSHIP_TRACK)))
            ro = round(float(tracker.get_relationship_score(actor.sim_id, track=RelationshipTrack.ROMANCE_TRACK)))
        except Exception:
            continue
        if fr == 0 and ro == 0:
            continue
        kind = "romance" if ro >= 15 else ("rivalry" if fr <= -20 else "friendship")
        if filter_mode != "all" and filter_mode != kind:
            continue
        mood = getattr(sim_info.get_mood(), "__name__", "fine").replace("mood_", "")
        name = (getattr(sim_info, "first_name", "") + " " + getattr(sim_info, "last_name", "")).strip()[:28]
        nodes.append("{}:{}:{}:{}:{}".format(sim_info.sim_id, name, fr, ro, mood))
        if len(nodes) >= 10:
            break

    actor_name = (getattr(actor, "first_name", "") + " " + getattr(actor, "last_name", "")).strip()[:28]
    _send_hud(actor, "tree_v1", filter_mode, actor_name, ";".join(nodes))


# ==================== 3. IN-GAME TOWNFEED SOCIAL NETWORK ====================
@sims4.commands.Command("townwhisper.feed", command_type=sims4.commands.CommandType.Live)
def cmd_feed(action: str = "open", arg: str = "", _connection=None):
    actor = services.active_sim_info()
    if actor is None:
        return
    branch = _current_branch_str()
    if not branch:
        return

    def worker():
        try:
            if action == "like" and arg:
                _http_json("POST", "/v1/studio/feed/{}/like?branch_id={}".format(arg, branch))
            elif action == "post" and arg:
                text = _decode_hex_utf16(arg) or arg
                actor_name = (getattr(actor, "first_name", "") + " " + getattr(actor, "last_name", "")).strip()
                _http_json(
                    "POST",
                    "/v1/studio/feed/post",
                    {
                        "branch_id": branch,
                        "author_sim_id": str(actor.sim_id),
                        "author_name": actor_name or "Sim",
                        "author_mood": "happy",
                        "body": text[:300],
                    },
                )
            data = _http_json("GET", "/v1/studio/feed?branch_id=" + branch)
            posts = data.get("posts") or []
            compact = []
            for p in posts[:5]:
                compact.append(
                    "{}~{}~{}~{}~{}".format(
                        p["post_id"],
                        str(p["author_name"])[:24],
                        str(p.get("author_mood", "fine"))[:16],
                        int(p.get("likes_count", 0)),
                        str(p.get("body", "")).replace("~", " ").replace(";", " ")[:140],
                    )
                )
            _send_hud(actor, "feed_v1", ";".join(compact))
        except Exception as err:
            log("FEED_INGAME_ERROR", "Ошибка загрузки TownFeed в игре", type(err).__name__)

    _run_async(worker)


# ==================== 4. IN-GAME SIM CUSTOMIZER (PRESETS, SLIDERS, HABITS, GOALS) ====================
@sims4.commands.Command("townwhisper.sim_profile", command_type=sims4.commands.CommandType.Live)
def cmd_sim_profile(action: str = "open", sim_id: str = "", field: str = "", value: str = "", _connection=None):
    actor = services.active_sim_info()
    if actor is None:
        return
    branch = _current_branch_str()
    target_id = sim_id or str(actor.sim_id)
    if not branch:
        return

    def worker():
        try:
            current = _http_json("GET", "/v1/studio/sim/{}?branch_id={}".format(target_id, branch))
            if action == "set" and field:
                story = current.get("story") or {}
                prof = current.get("profile") or {}
                payload = {
                    "branch_id": branch,
                    "speech_traits": story.get("speech_traits", ""),
                    "background": story.get("background", ""),
                    "world_notes": story.get("world_notes", ""),
                    "behavior_rules": prof.get("behavior_rules", ""),
                    "habits": prof.get("habits", ""),
                    "goals": prof.get("goals", ""),
                    "secrets": prof.get("secrets", ""),
                    "dynamic_summary": prof.get("dynamic_summary", ""),
                    "impression_of_actor": prof.get("impression_of_actor", ""),
                    "preset": prof.get("preset", "balanced"),
                    "sliders": dict(prof.get("sliders") or {}),
                    "autonomy_override": prof.get("autonomy_override", "default"),
                }
                if field in ("warmth", "drama", "verbosity", "flirt_openness", "autonomy_drive") and value.isdigit():
                    payload["sliders"][field] = max(0, min(100, int(value)))
                elif field == "preset":
                    payload["preset"] = value
                elif field in payload:
                    payload[field] = _decode_hex_utf16(value) or value
                _http_json("POST", "/v1/studio/sim/" + target_id, payload)
                current = _http_json("GET", "/v1/studio/sim/{}?branch_id={}".format(target_id, branch))

            prof = current.get("profile") or {}
            story = current.get("story") or {}
            sl = prof.get("sliders") or {}
            _send_hud(
                actor,
                "sim_studio_v1",
                target_id,
                prof.get("preset", "balanced"),
                sl.get("warmth", 55),
                sl.get("drama", 40),
                sl.get("verbosity", 50),
                sl.get("flirt_openness", 40),
                sl.get("autonomy_drive", 50),
                str(story.get("background", ""))[:120],
                str(prof.get("habits", ""))[:120],
                str(prof.get("goals", ""))[:120],
            )
        except Exception as err:
            log("SIM_STUDIO_INGAME_ERROR", "Ошибка редактора сима в игре", type(err).__name__)

    _run_async(worker)


# ==================== 5. IN-GAME CO-OP MULTIPLAYER + BACKGROUND SYNC ====================
def _coop_poll_tick(_alarm):
    if not _coop_state.get("room_id"):
        return
    actor = services.active_sim_info()
    if actor is None:
        return
    lot_name = ""
    try:
        lot = services.active_lot()
        lot_name = lot.get_lot_name() if lot else ""
    except Exception:
        pass
    actor_name = (getattr(actor, "first_name", "") + " " + getattr(actor, "last_name", "")).strip()
    mood = getattr(actor.get_mood(), "__name__", "fine").replace("mood_", "")

    def worker():
        try:
            _http_json(
                "POST",
                "/v1/coop/heartbeat",
                {
                    "room_id": _coop_state["room_id"],
                    "player_id": _coop_state["player_id"],
                    "display_name": actor_name or "Игрок",
                    "active_sim_id": str(actor.sim_id),
                    "active_sim_name": actor_name,
                    "current_lot": lot_name,
                    "mood": mood,
                },
            )
            st = _http_json("GET", "/v1/coop/state?room_id=" + _coop_state["room_id"])
            msgs = st.get("messages") or []
            if msgs:
                latest = msgs[-1]
                if latest["message_id"] != _coop_state["last_msg_id"]:
                    _coop_state["last_msg_id"] = latest["message_id"]
                    if latest["sender_player_id"] != _coop_state["player_id"]:
                        from phase0_dialogue import show_native_notice
                        show_native_notice(actor, actor, "Кооп · " + latest["sender_name"], latest["body"])
        except Exception:
            pass

    _run_async(worker)


def _ensure_coop_alarm():
    if _coop_state["alarm"] is not None:
        return
    _coop_state["alarm"] = alarms.add_alarm(
        _coop_state,
        clock.interval_in_sim_minutes(10),
        _coop_poll_tick,
        repeating=True,
    )


@sims4.commands.Command("townwhisper.coop", command_type=sims4.commands.CommandType.Live)
def cmd_coop(action: str = "open", arg1: str = "", arg2: str = "", _connection=None):
    actor = services.active_sim_info()
    if actor is None:
        return
    actor_name = (getattr(actor, "first_name", "") + " " + getattr(actor, "last_name", "")).strip() or "Игрок"
    if not _coop_state["player_id"]:
        _coop_state["player_id"] = "sim-" + str(actor.sim_id)

    def worker():
        try:
            if action == "create":
                res = _http_json(
                    "POST",
                    "/v1/coop/rooms",
                    {
                        "room_name": arg1 or "Общий город",
                        "player_id": _coop_state["player_id"],
                        "display_name": actor_name,
                        "shared_branch_id": _current_branch_str() or None,
                        "active_sim_id": str(actor.sim_id),
                        "active_sim_name": actor_name,
                    },
                )
                _coop_state["room_id"] = res["room_id"]
                _coop_state["invite_code"] = res["invite_code"]
                _coop_state["shared_branch_id"] = res["shared_branch_id"]
                _ensure_coop_alarm()
            elif action == "join" and arg1:
                res = _http_json(
                    "POST",
                    "/v1/coop/rooms/join",
                    {
                        "invite_code": arg1.upper(),
                        "player_id": _coop_state["player_id"],
                        "display_name": actor_name,
                        "active_sim_id": str(actor.sim_id),
                        "active_sim_name": actor_name,
                    },
                )
                _coop_state["room_id"] = res["room_id"]
                _coop_state["invite_code"] = res["invite_code"]
                _coop_state["shared_branch_id"] = res["shared_branch_id"]
                _ensure_coop_alarm()
            elif action == "say" and _coop_state["room_id"] and arg2:
                text = _decode_hex_utf16(arg2) or arg2
                _http_json(
                    "POST",
                    "/v1/coop/message",
                    {
                        "room_id": _coop_state["room_id"],
                        "sender_player_id": _coop_state["player_id"],
                        "sender_name": actor_name,
                        "sim_name": actor_name,
                        "mode": arg1 if arg1 in ("ic", "ooc") else "ic",
                        "body": text[:300],
                    },
                )

            if _coop_state["room_id"]:
                st = _http_json("GET", "/v1/coop/state?room_id=" + _coop_state["room_id"])
                players = [
                    "{}:{}".format(p.get("active_sim_name") or p["display_name"], "1" if p.get("online") else "0")
                    for p in (st.get("players") or [])[:6]
                ]
                msgs = [
                    "{}:{}".format(m.get("sim_name") or m["sender_name"], str(m["body"]).replace(";", " ")[:90])
                    for m in (st.get("messages") or [])[-4:]
                ]
                _send_hud(actor, "coop_v1", st["invite_code"], st["room_name"], ";".join(players), ";".join(msgs))
            else:
                _send_hud(actor, "coop_v1", "", "Нет активной комнаты", "", "")
        except Exception as err:
            log("COOP_INGAME_ERROR", "Ошибка коопа в игре", type(err).__name__)

    _run_async(worker)
