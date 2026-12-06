# Python 3.7 compatible (The Sims 4 runtime)
"""Native In-Game Phone & HUD Panel Controller for TownWhisper."""

import alarms
import clock
import services
import sims4.commands

from phase0_dialogue import read_local_token, show_native_notice, sim_name, valid_token
from phase0_wire import request_json
from townwhisper_branch import current_branch
from townwhisper_diagnostics import log
from townwhisper_forms import service_request
from townwhisper_native_speech import send_widget_frame
from townwhisper_settings import (
    current,
    load_settings,
    push_ui_state,
    save_setting,
    sync_ui_to_server,
)
from townwhisper_speech_wire import HUD_DIALOGUE_PREFIX, encode_hud


PRESET_SLIDERS = {
    "balanced": {"warmth": 55, "drama": 40, "verbosity": 50, "flirt_openness": 40, "autonomy_drive": 50},
    "drama": {"warmth": 35, "drama": 85, "verbosity": 60, "flirt_openness": 60, "autonomy_drive": 75},
    "romance": {"warmth": 80, "drama": 45, "verbosity": 55, "flirt_openness": 85, "autonomy_drive": 60},
    "cynic": {"warmth": 25, "drama": 55, "verbosity": 35, "flirt_openness": 25, "autonomy_drive": 45},
    "introvert": {"warmth": 50, "drama": 20, "verbosity": 30, "flirt_openness": 20, "autonomy_drive": 20},
}

_panel_state = {
    "rev": 0,
    "kind": "",
    "sim_id": "",
    "back_to": "",
    "zone": None,
    "branch": None,
    "actor_id": None,
}

_coop_state = {
    "room_id": None,
    "invite_code": None,
    "shared_branch_id": None,
    "use_shared_branch": False,
    "member_id": None,
    "member_token": None,
    "alarm": None,
    "zone": None,
    "actor_id": None,
    "last_msg_id": None,
    "last_invite_id": None,
}

_FEED_ERROR_MESSAGES = {
    "auth_error": "Сервер отклонил локальный ключ [AUTH-01].",
    "forbidden": "Доступ к разделу запрещён [AUTH-02].",
    "not_found": "Запись не найдена.",
    "conflict": "Конфликт данных или устаревшая комната.",
    "request_timeout": "Сервер не ответил вовремя [NET-02].",
}


def _error_text(reason, fallback="Нет связи с сервером Townwhisper [NET-01]."):
    if isinstance(reason, str) and reason in _FEED_ERROR_MESSAGES:
        return _FEED_ERROR_MESSAGES[reason]
    return fallback


def _sanitize_field(value, limit=180):
    text = str(value or "").replace("~", " ").replace(";", " ").replace("\r", " ").replace("\n", " ")
    text = " ".join(text.split())
    if len(text) > limit:
        text = text[:limit - 1] + "…"
    return text


def _fit_utf8(text, max_bytes):
    raw = str(text or "").encode("utf-8")
    if len(raw) <= max_bytes:
        return str(text or "")
    trimmed = raw[:max(0, max_bytes - 3)].decode("utf-8", "ignore").rstrip()
    return trimmed + "…" if trimmed else ""


def _decode_hex_utf16(hex_str):
    value = str(hex_str or "").strip()
    if not value:
        return ""
    if value.startswith("h:"):
        value = value[2:]
    if len(value) % 4 != 0:
        return ""
    try:
        return bytes.fromhex(value).decode("utf-16-be").strip()
    except ValueError:
        return ""


def _encode_hud_budgeted(kind, *fields):
    return encode_hud(HUD_DIALOGUE_PREFIX, kind, *(str(f) for f in fields))


def chunk_hud_v2_frames(target_kind, rev, req_id, payload_fields, max_bytes=2046):
    escaped = [str(f).replace("\t", " ") for f in payload_fields]
    full_text = "\t".join(escaped)
    safe_chunks = []
    # Reserve worst-case header overhead for v2|<kind>|<rev>|<req>|<idx>|<cnt>|
    header_budget = len("v2|{}|{}|{}|99|99|".format(target_kind, rev, req_id).encode("utf-8")) + 16
    raw_cap = max(128, (max_bytes - header_budget) // 2)
    pos = 0
    if not full_text:
        safe_chunks.append("")
    while pos < len(full_text):
        piece = full_text[pos:pos + raw_cap]
        while piece:
            probe_header = "v2|{}|{}|{}|99|99|".format(target_kind, rev, req_id)
            esc_piece = piece.replace("%", "%25").replace("|", "%7C").replace("\0", "\ufffd")
            if len((probe_header + esc_piece).encode("utf-8")) <= max_bytes:
                break
            piece = piece[:max(1, len(piece) - 40)]
        safe_chunks.append(piece)
        pos += len(piece)
    total = len(safe_chunks)
    frames = []
    for idx, chunk in enumerate(safe_chunks):
        frames.append(_encode_hud_budgeted("v2", target_kind, str(rev), str(req_id), str(idx), str(total), chunk))
    return frames


def _send_hud(actor, zone, kind, *fields):
    if actor is None or zone is None:
        return False
    frame = _encode_hud_budgeted(kind, *fields)
    return send_widget_frame(actor, frame, lambda: current(actor, zone), HUD_DIALOGUE_PREFIX)


def _send_hud_chunked(actor, zone, target_kind, rev, req_id, *payload_fields):
    if actor is None or zone is None:
        return False
    frames = chunk_hud_v2_frames(target_kind, rev, req_id, payload_fields)
    ok = True
    for frame in frames:
        if not send_widget_frame(actor, frame, lambda: current(actor, zone), HUD_DIALOGUE_PREFIX):
            ok = False
    return ok


def push_island(actor, zone, kind, title, cmd="", arg=""):
    return _send_hud(
        actor,
        zone,
        "island_v1",
        _sanitize_field(kind, 16),
        _sanitize_field(title, 60),
        _sanitize_field(cmd, 48),
        _sanitize_field(arg, 48),
    )


def _capture_context(kind="", sim_id="", back_to=None):
    actor = services.active_sim_info()
    zone = services.current_zone()
    branch = current_branch(services)
    if actor is None or zone is None:
        return None
    _panel_state["rev"] += 1
    _panel_state["kind"] = kind
    _panel_state["sim_id"] = sim_id or ""
    if back_to is not None:
        _panel_state["back_to"] = back_to
    elif kind != "sim_studio_v1":
        _panel_state["back_to"] = ""
    _panel_state["zone"] = zone
    _panel_state["branch"] = branch
    _panel_state["actor_id"] = actor.sim_id
    return actor, zone, branch, _panel_state["rev"]


def _is_panel_valid(ctx, expected_sim_id=None):
    if ctx is None:
        return False
    actor, zone, branch, rev = ctx
    if rev != _panel_state["rev"]:
        return False
    if not current(actor, zone) or current_branch(services) != branch:
        close_active_panel()
        return False
    if expected_sim_id is not None and _panel_state["sim_id"] != str(expected_sim_id):
        return False
    return True


def close_active_panel():
    _panel_state["rev"] += 1
    _panel_state["kind"] = ""
    _panel_state["sim_id"] = ""
    _panel_state["back_to"] = ""
    _panel_state["zone"] = None
    _panel_state["branch"] = None
    _panel_state["actor_id"] = None


def active_coop_branch_id(default_branch):
    if _coop_state.get("use_shared_branch") and _coop_state.get("shared_branch_id"):
        return _coop_state["shared_branch_id"]
    return default_branch


def _effective_branch(base_branch):
    if not base_branch:
        return ""
    return str(active_coop_branch_id(base_branch))


def _stop_coop_alarm():
    alarm = _coop_state.get("alarm")
    if alarm is not None:
        alarms.cancel_alarm(alarm)
        _coop_state["alarm"] = None


def _reset_coop_state():
    _stop_coop_alarm()
    _coop_state["room_id"] = None
    _coop_state["invite_code"] = None
    _coop_state["shared_branch_id"] = None
    _coop_state["use_shared_branch"] = False
    _coop_state["member_id"] = None
    _coop_state["member_token"] = None
    _coop_state["zone"] = None
    _coop_state["actor_id"] = None
    _coop_state["last_msg_id"] = None
    _coop_state["last_invite_id"] = None


def on_context_reset():
    close_active_panel()
    _stop_coop_alarm()


# ==================== 1. UI CONFIG & BUBBLE TIMERS ====================
def broadcast_ui_config(actor=None, status_msg="", state="ready"):
    actor = actor or services.active_sim_info()
    zone = services.current_zone()
    if actor is None or zone is None:
        return False
    s = load_settings()
    return _send_hud(
        actor,
        zone,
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
        state,
        _sanitize_field(status_msg, 80),
    )


@sims4.commands.Command("townwhisper.ui_config", command_type=sims4.commands.CommandType.Live)
def cmd_ui_config(action: str = "open", key: str = "", value: str = "", _connection=None):
    ctx = _capture_context("ui_config_v1")
    if ctx is None:
        return
    actor, zone, _, _ = ctx
    if action == "set" and key:
        parsed = value
        if key in ("bubble_duration_sec", "font_scale", "bubble_opacity") and value.isascii() and value.isdecimal():
            parsed = int(value)
        elif key == "show_thoughts":
            parsed = value in ("1", "true", "True")
        if save_setting(key, parsed):
            settings = load_settings()
            push_ui_state(actor, zone, settings)
            sync_ui_to_server(actor, zone, settings)
            broadcast_ui_config(actor, "Настройка сохранена", "ready")
            log("UI_CONFIG_SAVED", "Обновлена настройка интерфейса в игре", key)
        else:
            broadcast_ui_config(actor, "Недопустимое значение настройки", "error")
        return
    broadcast_ui_config(actor, "", "ready")


# ==================== 2. RELATIONSHIP & GOSSIP TREE ====================
@sims4.commands.Command("townwhisper.tree", command_type=sims4.commands.CommandType.Live)
def cmd_tree(filter_mode: str = "all", arg: str = "", _connection=None):
    if filter_mode == "open_sim" and arg:
        _panel_state["back_to"] = "tree"
        cmd_sim_profile("open", arg)
        return
    mode = filter_mode if filter_mode in ("all", "friendship", "romance", "rivalry", "gossip") else "all"
    ctx = _capture_context("tree_v1")
    if ctx is None:
        return
    actor, zone, base_branch, _ = ctx
    actor_name = _sanitize_field(sim_name(actor), 28)

    if mode != "gossip":
        from relationships.relationship_track import RelationshipTrack
        nodes = []
        manager = services.sim_info_manager()
        for sim_info in manager.get_all():
            if sim_info is actor or not getattr(sim_info, "is_human", True):
                continue
            tracker = getattr(sim_info, "relationship_tracker", None)
            if tracker is None:
                continue
            try:
                fr = round(float(tracker.get_relationship_score(actor.sim_id, track=RelationshipTrack.FRIENDSHIP_TRACK)))
                ro = round(float(tracker.get_relationship_score(actor.sim_id, track=RelationshipTrack.ROMANCE_TRACK)))
            except (AttributeError, TypeError, ValueError):
                continue
            if fr == 0 and ro == 0:
                continue
            kind = "romance" if ro >= 15 else ("rivalry" if fr <= -20 else "friendship")
            if mode != "all" and mode != kind:
                continue
            mood = getattr(sim_info.get_mood(), "__name__", "fine").replace("mood_", "")
            name = _sanitize_field(sim_name(sim_info), 26)
            nodes.append("{}~{}~{}~{}~{}".format(sim_info.sim_id, name, fr, ro, _sanitize_field(mood, 16)))
            if len(nodes) >= 8:
                break
        nodes_str = ";".join(nodes)
        state = "empty" if not nodes else "ready"
        _send_hud(actor, zone, "tree_v1", mode, actor_name, nodes_str, "", state, "")
        return

    token = read_local_token()
    eff_branch = _effective_branch(base_branch)
    if not eff_branch or not valid_token(token):
        _send_hud(actor, zone, "tree_v1", "gossip", actor_name, "", "", "error", "Откройте сохранение с сервером [NET-03].")
        return
    _send_hud(actor, zone, "tree_v1", "gossip", actor_name, "", "", "loading", "")

    def render_gossip(data):
        if not _is_panel_valid(ctx):
            return
        rows = (data or {}).get("gossip") or []
        items = []
        for g in rows[:5]:
            flag = "1" if g.get("delivered") else "0"
            fact = _sanitize_field(_fit_utf8(g.get("fact", ""), 140), 110)
            if fact:
                items.append("{}~{}".format(flag, fact))
        gossip_str = ";".join(items)
        state = "empty" if not items else "ready"
        _send_hud(actor, zone, "tree_v1", "gossip", actor_name, "", gossip_str, state, "")

    def on_error(reason):
        if not _is_panel_valid(ctx):
            return
        _send_hud(actor, zone, "tree_v1", "gossip", actor_name, "", "", "error", _error_text(reason))

    service_request(
        actor,
        "/v1/studio/gossip?branch_id=" + eff_branch,
        None,
        token,
        lambda: _is_panel_valid(ctx),
        render_gossip,
        timeout=8,
        transport=lambda _d, auth: request_json("GET", "/v1/studio/gossip?branch_id=" + eff_branch, None, auth),
        on_error=on_error,
    )


# ==================== 3. TOWNFEED SOCIAL NETWORK ====================
def _send_feed_frame(actor, zone, posts, page=0, status_msg="", state="ready", comments_post_id="", comments=()):
    start = page * 3
    page_posts = posts[start:start + 3]
    has_next = "1" if len(posts) > start + 3 else "0"
    compact_comments = []
    for c in list(comments)[:4]:
        author = _sanitize_field(_fit_utf8(c.get("author_name", "Сим"), 36), 22)
        cbody = _sanitize_field(_fit_utf8(c.get("body", ""), 110), 80)
        compact_comments.append("{}~{}".format(author, cbody))
    comments_str = ";".join(compact_comments)

    compact_posts = []
    for p in page_posts:
        entry = "{}~{}~{}~{}~{}~{}".format(
            p["post_id"],
            _sanitize_field(_fit_utf8(p.get("author_name", "Сим"), 40), 24),
            _sanitize_field(p.get("author_mood", "fine"), 16),
            int(p.get("likes_count", 0)),
            len(p.get("comments") or ()),
            _sanitize_field(_fit_utf8(p.get("body", ""), 180), 120),
        )
        candidate = compact_posts + [entry]
        try:
            _encode_hud_budgeted(
                "feed_v1", state, page, has_next, _sanitize_field(status_msg, 80),
                ";".join(candidate), comments_post_id, comments_str,
            )
            compact_posts = candidate
        except ValueError:
            break

    if state == "ready" and not compact_posts:
        state = "empty"
    _send_hud(
        actor,
        zone,
        "feed_v1",
        state,
        page,
        has_next,
        _sanitize_field(status_msg, 80),
        ";".join(compact_posts),
        comments_post_id,
        comments_str,
    )


@sims4.commands.Command("townwhisper.feed", command_type=sims4.commands.CommandType.Live)
def cmd_feed(action: str = "open", arg1: str = "", arg2: str = "", _connection=None):
    ctx = _capture_context("feed_v1")
    if ctx is None:
        return
    actor, zone, base_branch, _ = ctx
    token = read_local_token()
    eff_branch = _effective_branch(base_branch)
    if not eff_branch or not valid_token(token):
        _send_hud(actor, zone, "feed_v1", "error", 0, 0, "Откройте сохранение с сервером [NET-03].", "", "", "")
        return

    page = int(arg1) if action in ("open", "refresh", "page") and arg1.isascii() and arg1.isdecimal() else 0
    comments_pid = arg1 if action in ("comments", "comment") and arg1 else ""
    _send_hud(actor, zone, "feed_v1", "loading", page, 0, "", "", comments_pid, "")

    def load_feed(status_msg=""):
        def on_loaded(data):
            if not _is_panel_valid(ctx):
                return
            posts = (data or {}).get("posts") or []
            comments = []
            if comments_pid:
                match = next((p for p in posts if p.get("post_id") == comments_pid), None)
                comments = (match or {}).get("comments") or []
            _send_feed_frame(actor, zone, posts, page=page, status_msg=status_msg,
                             state="ready" if posts else "empty",
                             comments_post_id=comments_pid, comments=comments)

        def on_err(reason):
            if not _is_panel_valid(ctx):
                return
            _send_hud(actor, zone, "feed_v1", "error", page, 0, _error_text(reason), "", comments_pid, "")

        service_request(
            actor,
            "/v1/studio/feed?branch_id=" + eff_branch,
            None,
            token,
            lambda: _is_panel_valid(ctx),
            on_loaded,
            timeout=10,
            transport=lambda _d, auth: request_json("GET", "/v1/studio/feed?branch_id=" + eff_branch, None, auth),
            on_error=on_err,
        )

    if action == "like" and arg1:
        service_request(
            actor,
            "/v1/studio/feed/{}/like?branch_id={}".format(arg1, eff_branch),
            {},
            token,
            lambda: _is_panel_valid(ctx),
            lambda _res: load_feed(),
            timeout=8,
            on_error=lambda reason: _send_hud(actor, zone, "feed_v1", "error", page, 0, _error_text(reason), "", "", ""),
        )
        return

    if action == "post" and arg1:
        text = _decode_hex_utf16(arg1)
        if len(text) < 2:
            load_feed("Введите не менее 2 символов.")
            return
        actor_name = sim_name(actor) or "Сим"
        mood = getattr(actor.get_mood(), "__name__", "happy").replace("mood_", "")
        payload = {
            "branch_id": eff_branch,
            "author_sim_id": str(actor.sim_id),
            "author_name": actor_name,
            "author_mood": mood,
            "body": text[:300],
        }
        service_request(
            actor,
            "/v1/studio/feed/post",
            payload,
            token,
            lambda: _is_panel_valid(ctx),
            lambda _res: load_feed("Публикация добавлена"),
            timeout=10,
            on_error=lambda reason: _send_hud(actor, zone, "feed_v1", "error", page, 0, _error_text(reason), "", "", ""),
        )
        return

    if action == "comment" and arg1 and arg2:
        text = _decode_hex_utf16(arg2)
        if not text:
            load_feed("Введите комментарий.")
            return
        actor_name = sim_name(actor) or "Сим"
        mood = getattr(actor.get_mood(), "__name__", "fine").replace("mood_", "")
        payload = {
            "branch_id": eff_branch,
            "author_sim_id": str(actor.sim_id),
            "author_name": actor_name,
            "author_mood": mood,
            "body": text[:280],
        }
        service_request(
            actor,
            "/v1/studio/feed/{}/comment".format(arg1),
            payload,
            token,
            lambda: _is_panel_valid(ctx),
            lambda _res: load_feed("Комментарий отправлен"),
            timeout=10,
            on_error=lambda reason: _send_hud(actor, zone, "feed_v1", "error", page, 0, _error_text(reason), "", comments_pid, ""),
        )
        return

    if action == "generate":
        actor_name = sim_name(actor) or "Сим"
        mood = getattr(actor.get_mood(), "__name__", "fine").replace("mood_", "")
        payload = {
            "branch_id": eff_branch,
            "author_sim_id": str(actor.sim_id),
            "author_name": actor_name,
            "author_mood": mood,
        }
        service_request(
            actor,
            "/v1/studio/feed/generate",
            payload,
            token,
            lambda: _is_panel_valid(ctx),
            lambda _res: load_feed("Добавлена новая запись"),
            timeout=15,
            on_error=lambda reason: _send_hud(actor, zone, "feed_v1", "error", page, 0, _error_text(reason), "", "", ""),
        )
        return

    load_feed()


# ==================== 4. SIM PROFILE CUSTOMIZER ====================
def _resolve_sim_display_name(sim_id):
    try:
        mgr = services.sim_info_manager()
        sim = mgr.get(int(sim_id)) if mgr is not None and str(sim_id).isdigit() else None
        if sim is not None:
            return _sanitize_field(sim_name(sim), 32)
    except (AttributeError, TypeError, ValueError):
        pass
    return "Сим " + str(sim_id)


def _send_sim_studio(actor, zone, sim_id, data, state="ready", status_msg="", back_to=""):
    prof = (data or {}).get("profile") or {}
    story = (data or {}).get("story") or {}
    sl = prof.get("sliders") or {}
    name = _resolve_sim_display_name(sim_id)
    bg = _sanitize_field(_fit_utf8(story.get("background", ""), 140), 90)
    habits = _sanitize_field(_fit_utf8(prof.get("habits", ""), 140), 90)
    goals = _sanitize_field(_fit_utf8(prof.get("goals", ""), 140), 90)
    rules = _sanitize_field(_fit_utf8(prof.get("behavior_rules", ""), 140), 90)
    clothing = _sanitize_field(_fit_utf8(prof.get("clothing", ""), 140), 90)
    _send_hud(
        actor,
        zone,
        "sim_studio_v1",
        sim_id,
        prof.get("preset", "balanced"),
        sl.get("warmth", 55),
        sl.get("drama", 40),
        sl.get("verbosity", 50),
        sl.get("flirt_openness", 40),
        sl.get("autonomy_drive", 50),
        bg,
        habits,
        goals,
        name,
        rules,
        clothing,
        state,
        _sanitize_field(status_msg, 80),
        back_to,
    )


@sims4.commands.Command("townwhisper.sim_profile", command_type=sims4.commands.CommandType.Live)
def cmd_sim_profile(action: str = "open", sim_id: str = "", field: str = "", value: str = "", _connection=None):
    if action == "pick":
        actor = services.active_sim_info()
        if actor is None:
            return
        from townwhisper_hub import pick_sim
        pick_sim(actor, lambda _owner, chosen: cmd_sim_profile("open", str(chosen.sim_id)), include_actor=True)
        return

    actor_now = services.active_sim_info()
    if actor_now is None:
        return
    target_id = str(sim_id or actor_now.sim_id)
    back_to = _panel_state.get("back_to", "") if _panel_state.get("back_to") == "tree" else ""
    ctx = _capture_context("sim_studio_v1", sim_id=target_id, back_to=back_to)
    if ctx is None:
        return
    actor, zone, base_branch, _ = ctx
    token = read_local_token()
    eff_branch = _effective_branch(base_branch)
    if not eff_branch or not valid_token(token):
        _send_sim_studio(actor, zone, target_id, None, state="error",
                         status_msg="Откройте сохранение с сервером [NET-03].", back_to=back_to)
        return

    _send_sim_studio(actor, zone, target_id, None, state="loading", status_msg="Загрузка профиля…", back_to=back_to)
    get_path = "/v1/studio/sim/{}?branch_id={}".format(target_id, eff_branch)

    def on_loaded(current_data):
        if not _is_panel_valid(ctx, expected_sim_id=target_id):
            return
        if action in ("set", "set_hex", "preset") and (field or action == "preset"):
            story = current_data.get("story") or {}
            prof = current_data.get("profile") or {}
            payload = {
                "branch_id": eff_branch,
                "speech_traits": story.get("speech_traits", ""),
                "background": story.get("background", ""),
                "world_notes": story.get("world_notes", ""),
                "behavior_rules": prof.get("behavior_rules", ""),
                "habits": prof.get("habits", ""),
                "goals": prof.get("goals", ""),
                "secrets": prof.get("secrets", ""),
                "clothing": prof.get("clothing", ""),
                "dynamic_summary": prof.get("dynamic_summary", ""),
                "impression_of_actor": prof.get("impression_of_actor", ""),
                "preset": prof.get("preset", "balanced"),
                "sliders": dict(prof.get("sliders") or {}),
                "autonomy_override": prof.get("autonomy_override", "default"),
            }
            if action == "preset" or field == "preset":
                preset_key = field if action == "preset" else value
                if preset_key in PRESET_SLIDERS:
                    payload["preset"] = preset_key
                    payload["sliders"] = dict(PRESET_SLIDERS[preset_key])
            elif field in ("warmth", "drama", "verbosity", "flirt_openness", "autonomy_drive"):
                if value.isascii() and value.isdecimal():
                    payload["sliders"][field] = max(0, min(100, int(value)))
            elif field in payload:
                decoded = _decode_hex_utf16(value) if action == "set_hex" else (_decode_hex_utf16(value) or value)
                payload[field] = decoded

            def on_saved(saved_res):
                if not _is_panel_valid(ctx, expected_sim_id=target_id):
                    return
                updated = {
                    "story": {
                        "speech_traits": payload["speech_traits"],
                        "background": payload["background"],
                        "world_notes": payload["world_notes"],
                    },
                    "profile": (saved_res or {}).get("profile") or payload,
                }
                _send_sim_studio(actor, zone, target_id, updated, state="ready",
                                 status_msg="Профиль сохранён", back_to=back_to)

            def on_save_err(reason):
                if not _is_panel_valid(ctx, expected_sim_id=target_id):
                    return
                _send_sim_studio(actor, zone, target_id, current_data, state="error",
                                 status_msg=_error_text(reason), back_to=back_to)

            service_request(
                actor,
                "/v1/studio/sim/" + target_id,
                payload,
                token,
                lambda: _is_panel_valid(ctx, expected_sim_id=target_id),
                on_saved,
                timeout=10,
                on_error=on_save_err,
            )
            return

        _send_sim_studio(actor, zone, target_id, current_data, state="ready", status_msg="", back_to=back_to)

    def on_load_err(reason):
        if not _is_panel_valid(ctx, expected_sim_id=target_id):
            return
        _send_sim_studio(actor, zone, target_id, None, state="error",
                         status_msg=_error_text(reason), back_to=back_to)

    service_request(
        actor,
        get_path,
        None,
        token,
        lambda: _is_panel_valid(ctx, expected_sim_id=target_id),
        on_loaded,
        timeout=10,
        transport=lambda _d, auth: request_json("GET", get_path, None, auth),
        on_error=on_load_err,
    )


# ==================== 5. CO-OP MULTIPLAYER ====================
def _send_coop_frame(actor, zone, state_data=None, state="idle", status_msg=""):
    st = state_data or {}
    self_pid = _coop_state.get("member_id") or ""
    players = []
    for p in (st.get("players") or [])[:5]:
        players.append("{}~{}~{}~{}~{}".format(
            p.get("player_id", ""),
            _sanitize_field(p.get("active_sim_name") or p.get("display_name") or "Игрок", 22),
            "1" if p.get("online") else "0",
            _sanitize_field(p.get("current_lot") or "", 20),
            _sanitize_field(p.get("mood") or "fine", 14),
        ))
    msgs = []
    for m in (st.get("messages") or [])[-4:]:
        msgs.append("{}~{}~{}".format(
            _sanitize_field(m.get("mode", "ic"), 8),
            _sanitize_field(m.get("sim_name") or m.get("sender_name") or "", 20),
            _sanitize_field(_fit_utf8(m.get("body", ""), 120), 80),
        ))
    invites = []
    for inv in (st.get("invites") or []):
        if inv.get("status") == "pending" and (not self_pid or inv.get("to_player_id") == self_pid):
            invites.append("{}~{}~{}~{}".format(
                inv.get("invite_id", ""),
                _sanitize_field(inv.get("from_sim_name", "Игрок"), 22),
                _sanitize_field(inv.get("kind", "visit"), 10),
                _sanitize_field(inv.get("note") or inv.get("lot_name") or "", 40),
            ))
            if len(invites) >= 3:
                break

    _send_hud(
        actor,
        zone,
        "coop_v1",
        st.get("invite_code") or _coop_state.get("invite_code") or "",
        _sanitize_field(st.get("room_name") or ("Нет активной комнаты" if state == "idle" else ""), 36),
        ";".join(players),
        ";".join(msgs),
        ";".join(invites),
        "1" if _coop_state.get("use_shared_branch") else "0",
        state,
        _sanitize_field(status_msg, 80),
        self_pid,
    )


def _coop_headers():
    token = _coop_state.get("member_token")
    return {"X-Coop-Member-Token": token} if token else {}


def _coop_poll_tick(_alarm):
    room_id = _coop_state.get("room_id")
    member_id = _coop_state.get("member_id")
    member_token = _coop_state.get("member_token")
    if not room_id or not member_id or not member_token:
        _stop_coop_alarm()
        return
    actor = services.active_sim_info()
    zone = services.current_zone()
    if actor is None or zone is None or zone is not _coop_state.get("zone") or actor.sim_id != _coop_state.get("actor_id"):
        _stop_coop_alarm()
        return
    token = read_local_token()
    if not valid_token(token):
        return
    lot_name = ""
    try:
        lot = services.active_lot()
        lot_name = lot.get_lot_name() if lot else ""
    except (AttributeError, TypeError, RuntimeError):
        pass
    actor_name = sim_name(actor) or "Игрок"
    mood = getattr(actor.get_mood(), "__name__", "fine").replace("mood_", "")

    def is_room_live():
        return (_coop_state.get("room_id") == room_id and services.current_zone() is zone
                and services.active_sim_info() is actor)

    def poll_state(_hb):
        if not is_room_live():
            return
        headers = _coop_headers()
        path = "/v1/coop/state?room_id=" + str(room_id)

        def on_state(st):
            if not is_room_live() or not st:
                return
            msgs = st.get("messages") or []
            if msgs:
                latest = msgs[-1]
                if latest["message_id"] != _coop_state["last_msg_id"]:
                    _coop_state["last_msg_id"] = latest["message_id"]
                    if latest.get("sender_player_id") != member_id and latest.get("mode") != "system":
                        push_island(actor, zone, "message", "{}: {}".format(latest.get("sender_name", ""), latest.get("body", ""))[:44], "townwhisper.coop", "open")
                        show_native_notice(actor, actor, "Кооп · " + latest.get("sender_name", ""), latest.get("body", ""))
            invites = [i for i in (st.get("invites") or []) if i.get("status") == "pending" and i.get("to_player_id") == member_id]
            if invites and invites[0]["invite_id"] != _coop_state["last_invite_id"]:
                _coop_state["last_invite_id"] = invites[0]["invite_id"]
                push_island(actor, zone, "invite", "Приглашение от {}".format(invites[0].get("from_sim_name", ""))[:44], "townwhisper.coop", "open")
                show_native_notice(actor, actor, "Кооп · Приглашение",
                                   "{}: {}".format(invites[0].get("from_sim_name", ""), invites[0].get("note") or invites[0].get("kind", "")))
            if _panel_state.get("kind") == "coop_v1":
                _send_coop_frame(actor, zone, st, state="active")

        def on_poll_error(reason):
            if reason in ("auth_error", "forbidden", "not_found"):
                _reset_coop_state()

        service_request(
            actor,
            path,
            None,
            token,
            is_room_live,
            on_state,
            timeout=6,
            transport=lambda _d, auth: request_json("GET", path, None, auth, extra_headers=headers),
            on_error=on_poll_error,
        )

    hb_payload = {
        "room_id": room_id,
        "player_id": member_id,
        "display_name": actor_name,
        "active_sim_id": str(actor.sim_id),
        "active_sim_name": actor_name,
        "current_lot": lot_name,
        "mood": mood,
    }
    headers = _coop_headers()
    service_request(
        actor,
        "/v1/coop/heartbeat",
        hb_payload,
        token,
        is_room_live,
        poll_state,
        timeout=5,
        transport=lambda data, auth: request_json("POST", "/v1/coop/heartbeat", data, auth, extra_headers=headers),
    )


def _ensure_coop_alarm(actor, zone):
    _stop_coop_alarm()
    _coop_state["zone"] = zone
    _coop_state["actor_id"] = actor.sim_id
    alarm = alarms.add_alarm_real_time(
        actor,
        clock.interval_in_real_seconds(6),
        _coop_poll_tick,
        repeating=True,
        cross_zone=False,
    )
    _coop_state["alarm"] = alarm


@sims4.commands.Command("townwhisper.coop", command_type=sims4.commands.CommandType.Live)
def cmd_coop(action: str = "open", arg1: str = "", arg2: str = "", _connection=None):
    ctx = _capture_context("coop_v1")
    if ctx is None:
        return
    actor, zone, base_branch, _ = ctx
    token = read_local_token()
    if not valid_token(token):
        _send_coop_frame(actor, zone, None, state="error", status_msg="Локальный ключ сервера не найден [NET-03].")
        return

    actor_name = sim_name(actor) or "Игрок"

    def refresh_room(status_msg=""):
        room_id = _coop_state.get("room_id")
        if not room_id:
            _send_coop_frame(actor, zone, None, state="idle", status_msg=status_msg)
            return
        headers = _coop_headers()
        path = "/v1/coop/state?room_id=" + str(room_id)
        service_request(
            actor,
            path,
            None,
            token,
            lambda: _is_panel_valid(ctx),
            lambda st: _send_coop_frame(actor, zone, st, state="active" if st else "idle", status_msg=status_msg),
            timeout=8,
            transport=lambda _d, auth: request_json("GET", path, None, auth, extra_headers=headers),
            on_error=lambda reason: _send_coop_frame(actor, zone, None, state="error", status_msg=_error_text(reason)),
        )

    if action == "toggle_branch":
        _coop_state["use_shared_branch"] = not bool(_coop_state.get("use_shared_branch"))
        refresh_room("Общая ветка: " + ("включена" if _coop_state["use_shared_branch"] else "выключена"))
        return

    if action == "leave":
        room_id = _coop_state.get("room_id")
        headers = _coop_headers()
        _reset_coop_state()
        if room_id and headers:
            service_request(
                actor,
                "/v1/coop/leave",
                {"room_id": room_id},
                token,
                lambda: _is_panel_valid(ctx),
                lambda _res: _send_coop_frame(actor, zone, None, state="idle", status_msg="Вы вышли из комнаты"),
                timeout=6,
                transport=lambda data, auth: request_json("POST", "/v1/coop/leave", data, auth, extra_headers=headers),
                on_error=lambda _r: _send_coop_frame(actor, zone, None, state="idle", status_msg="Вы вышли из комнаты"),
            )
        else:
            _send_coop_frame(actor, zone, None, state="idle", status_msg="Вы вышли из комнаты")
        return

    _send_coop_frame(actor, zone, None, state="loading", status_msg="Загрузка комнаты…")

    if action == "create":
        room_name = _decode_hex_utf16(arg1) or arg1 or "Общий город"
        payload = {
            "room_name": room_name[:80],
            "player_id": "sim-" + str(actor.sim_id),
            "display_name": actor_name,
            "shared_branch_id": str(base_branch) if base_branch else None,
            "active_sim_id": str(actor.sim_id),
            "active_sim_name": actor_name,
        }

        def on_created(res):
            if not _is_panel_valid(ctx):
                return
            _coop_state["room_id"] = res["room_id"]
            _coop_state["invite_code"] = res["invite_code"]
            _coop_state["shared_branch_id"] = res["shared_branch_id"]
            _coop_state["member_id"] = res["member_id"]
            _coop_state["member_token"] = res["member_token"]
            _ensure_coop_alarm(actor, zone)
            refresh_room("Комната создана: " + res["invite_code"])

        service_request(
            actor,
            "/v1/coop/rooms",
            payload,
            token,
            lambda: _is_panel_valid(ctx),
            on_created,
            timeout=10,
            on_error=lambda reason: _send_coop_frame(actor, zone, None, state="error", status_msg=_error_text(reason)),
        )
        return

    if action == "join" and arg1:
        code = (_decode_hex_utf16(arg1) or arg1).strip().upper()
        payload = {
            "invite_code": code,
            "player_id": "sim-" + str(actor.sim_id),
            "display_name": actor_name,
            "active_sim_id": str(actor.sim_id),
            "active_sim_name": actor_name,
        }

        def on_joined(res):
            if not _is_panel_valid(ctx):
                return
            _coop_state["room_id"] = res["room_id"]
            _coop_state["invite_code"] = res["invite_code"]
            _coop_state["shared_branch_id"] = res["shared_branch_id"]
            _coop_state["member_id"] = res["member_id"]
            _coop_state["member_token"] = res["member_token"]
            _ensure_coop_alarm(actor, zone)
            refresh_room("Подключено: " + res["invite_code"])

        service_request(
            actor,
            "/v1/coop/rooms/join",
            payload,
            token,
            lambda: _is_panel_valid(ctx),
            on_joined,
            timeout=10,
            on_error=lambda reason: _send_coop_frame(actor, zone, None, state="error", status_msg=_error_text(reason, "Комната с таким кодом не найдена.")),
        )
        return

    if action == "say" and _coop_state.get("room_id") and arg2:
        text = _decode_hex_utf16(arg2) or arg2
        headers = _coop_headers()
        payload = {
            "room_id": _coop_state["room_id"],
            "sender_player_id": _coop_state["member_id"],
            "sender_name": actor_name,
            "sim_name": actor_name,
            "mode": arg1 if arg1 in ("ic", "ooc") else "ic",
            "body": text[:300],
        }
        service_request(
            actor,
            "/v1/coop/message",
            payload,
            token,
            lambda: _is_panel_valid(ctx),
            lambda _res: refresh_room("Сообщение отправлено"),
            timeout=8,
            transport=lambda data, auth: request_json("POST", "/v1/coop/message", data, auth, extra_headers=headers),
            on_error=lambda reason: _send_coop_frame(actor, zone, None, state="error", status_msg=_error_text(reason)),
        )
        return

    if action == "invite" and _coop_state.get("room_id") and arg1:
        headers = _coop_headers()
        payload = {
            "room_id": _coop_state["room_id"],
            "from_player_id": _coop_state["member_id"],
            "from_sim_name": actor_name,
            "to_player_id": arg1,
            "kind": arg2 if arg2 in ("visit", "scene", "date") else "visit",
            "note": "Заходи в гости!",
        }
        service_request(
            actor,
            "/v1/coop/invite",
            payload,
            token,
            lambda: _is_panel_valid(ctx),
            lambda _res: refresh_room("Приглашение отправлено"),
            timeout=8,
            transport=lambda data, auth: request_json("POST", "/v1/coop/invite", data, auth, extra_headers=headers),
            on_error=lambda reason: _send_coop_frame(actor, zone, None, state="error", status_msg=_error_text(reason)),
        )
        return

    if action == "respond" and _coop_state.get("room_id") and arg1:
        headers = _coop_headers()
        accept = arg2 == "accept"
        path = "/v1/coop/invite/{}/respond".format(arg1)
        service_request(
            actor,
            path,
            {"room_id": _coop_state["room_id"], "accept": accept},
            token,
            lambda: _is_panel_valid(ctx),
            lambda _res: refresh_room("Приглашение принято" if accept else "Приглашение отклонено"),
            timeout=8,
            transport=lambda data, auth: request_json("POST", path, data, auth, extra_headers=headers),
            on_error=lambda reason: _send_coop_frame(actor, zone, None, state="error", status_msg=_error_text(reason)),
        )
        return

    refresh_room()


# ==================== 6. IN-GAME MEMORY V2 SCREEN ====================
def _send_memory_frame(actor, zone, sim_id, sim_label, filter_kind, items, state="ready", status_msg=""):
    rows = []
    for item in (items or [])[:4]:
        mid = _sanitize_field(item.get("memory_id", ""), 40)
        kind = _sanitize_field(item.get("kind", "dialogue"), 20)
        pinned = "1" if item.get("pinned") else "0"
        summary = _sanitize_field(item.get("summary", ""), 95)
        rows.append("~".join((mid, kind, pinned, summary)))
    packed = _fit_utf8(";".join(rows), 1550)
    return _send_hud_chunked(
        actor,
        zone,
        "memory_v1",
        _panel_state["rev"],
        "mem-" + str(_panel_state["rev"]),
        str(sim_id),
        _sanitize_field(sim_label, 40),
        filter_kind or "all",
        packed,
        state,
        _sanitize_field(status_msg, 120),
    )


@sims4.commands.Command("townwhisper.memory", command_type=sims4.commands.CommandType.Live)
def cmd_memory(action: str = "open", sim_id_arg: str = "", extra: str = "", _connection=None):
    target_sim, target_name = _resolve_target_sim(sim_id_arg)
    if target_sim is None:
        return
    sid_str = str(target_sim.sim_id)
    sim_label = target_name or ("Сим " + sid_str)
    ctx = _capture_context("memory_v1", sid_str)
    if ctx is None:
        return
    actor, zone, branch, _ = ctx
    if branch is None:
        _send_memory_frame(actor, zone, sid_str, sim_label, "all", [], state="empty", status_msg="Сохраните игру, чтобы открыть память V2.")
        return

    token = read_local_token()
    if not valid_token(token):
        _send_memory_frame(actor, zone, sid_str, sim_label, "all", [], state="error", status_msg="Локальный ключ сервера не найден [NET-03].")
        return

    filter_kind = extra if (action == "open" and extra in ("all", "manual", "dialogue", "reflection")) else "all"
    _send_memory_frame(actor, zone, sid_str, sim_label, filter_kind, [], state="loading", status_msg="Загрузка памяти…")

    def fetch_list(status_msg=""):
        path = "/v1/studio/memories/{}?branch_id={}&kind={}".format(sid_str, _effective_branch(branch), filter_kind)

        def on_loaded(res):
            if not _is_panel_valid(ctx, expected_sim_id=sid_str):
                return
            entries = (res or {}).get("memories") or []
            _send_memory_frame(actor, zone, sid_str, sim_label, filter_kind, entries, state="ready" if entries else "empty", status_msg=status_msg)

        service_request(
            actor,
            path,
            None,
            token,
            lambda: _is_panel_valid(ctx, expected_sim_id=sid_str),
            on_loaded,
            timeout=8,
            transport=lambda _d, auth: get_json(path, auth),
            on_error=lambda reason: _send_memory_frame(actor, zone, sid_str, sim_label, filter_kind, [], state="error", status_msg=_error_text(reason)),
        )

    if action == "add" and extra:
        text = _decode_hex_utf16(extra)
        if not text:
            fetch_list("Введите текст заметки")
            return
        path = "/v1/studio/memories/{}".format(sid_str)
        payload = {
            "branch_id": _effective_branch(branch),
            "actor_sim_id": str(actor.sim_id),
            "summary": text[:280],
            "importance": 5,
            "pinned": True,
        }
        service_request(
            actor,
            path,
            payload,
            token,
            lambda: _is_panel_valid(ctx, expected_sim_id=sid_str),
            lambda _res: fetch_list("Заметка запомнена"),
            timeout=8,
            on_error=lambda reason: _send_memory_frame(actor, zone, sid_str, sim_label, filter_kind, [], state="error", status_msg=_error_text(reason)),
        )
        return

    if action == "pin" and ":" in extra:
        mid, flag = extra.split(":", 1)
        path = "/v1/studio/memories/{}/pin".format(mid)
        service_request(
            actor,
            path,
            {"branch_id": _effective_branch(branch), "pinned": flag == "1"},
            token,
            lambda: _is_panel_valid(ctx, expected_sim_id=sid_str),
            lambda _res: fetch_list("Закреплено" if flag == "1" else "Откреплено"),
            timeout=6,
            transport=lambda data, auth: request_json("PATCH", path, data, auth),
            on_error=lambda reason: _send_memory_frame(actor, zone, sid_str, sim_label, filter_kind, [], state="error", status_msg=_error_text(reason)),
        )
        return

    if action == "delete" and extra:
        path = "/v1/studio/memories/{}?branch_id={}".format(extra, _effective_branch(branch))
        service_request(
            actor,
            path,
            None,
            token,
            lambda: _is_panel_valid(ctx, expected_sim_id=sid_str),
            lambda _res: fetch_list("Воспоминание исключено из контекста"),
            timeout=6,
            transport=lambda _d, auth: request_json("DELETE", path, None, auth),
            on_error=lambda reason: _send_memory_frame(actor, zone, sid_str, sim_label, filter_kind, [], state="error", status_msg=_error_text(reason)),
        )
        return

    fetch_list()
