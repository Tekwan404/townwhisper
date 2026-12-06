"""TownWhisper 1.3.1 — Weighted Episodic Memory, Full Sim Profile (with habits & goals),
Reflections, Gossip Engine & Persistent UI/Runtime Settings.
"""

from __future__ import annotations

import json
import math
import re
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from townwhisper_prompts import BEHAVIOR_PRESETS

REFLECTION_IMPORTANCE_THRESHOLD = 10

STOP_WORDS = {
    "привет", "давай", "почему", "когда", "можешь", "расскажи", "помнишь", "просто", "вообще",
    "сейчас", "очень", "будет", "можно", "нужно", "тебя", "меня", "этого", "потом", "здесь",
    "hello", "about", "remember", "really", "could", "would", "should", "there", "their", "think",
}

DEFAULT_UI_SETTINGS: dict[str, Any] = {
    "theme": "dusk",
    "dialogue_size": "standard",       # compact | standard | wide | large
    "bubble_duration_mode": "auto",    # auto | fixed | manual
    "bubble_duration_sec": 12,         # 3..30
    "font_scale": 100,                 # 85..130
    "bubble_opacity": 96,              # 70..100
    "hud_position": "mid_left",        # top_left | mid_left | bottom_left | top_right | hidden
    "effects_mode": "full",            # full | subtle | off
    "show_thoughts": True,
}


def tokenize_terms(text: str) -> set[str]:
    words = re.findall(r"[^\W\d_]{4,}", (text or "").casefold())
    stems: set[str] = set()
    for word in words:
        if word in STOP_WORDS:
            continue
        stems.add(word[:5] if len(word) >= 6 else word)
    return stems


def score_memory(
    *,
    summary: str,
    tags: list[str],
    importance: int,
    pinned: bool,
    created_at: datetime,
    query_terms: set[str],
    now: datetime | None = None,
) -> float:
    now = now or datetime.now(timezone.utc)
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    hours_ago = max(0.0, (now - created_at).total_seconds() / 3600.0)
    recency = math.exp(-0.025 * hours_ago)
    importance_norm = max(1, min(5, int(importance or 1))) / 5.0

    relevance = 0.0
    if query_terms:
        mem_terms = tokenize_terms(summary) | {t.casefold()[:5] for t in (tags or [])}
        overlap = len(query_terms & mem_terms)
        if overlap:
            relevance = min(1.0, overlap / max(1.0, min(len(query_terms), 4.0)))

    pin_bonus = 0.45 if pinned else 0.0
    return 0.30 * recency + 0.35 * importance_norm + 0.35 * relevance + pin_bonus


def default_sim_profile(sim_id: str) -> dict[str, Any]:
    return {
        "sim_id": sim_id,
        "clothing": "",
        "behavior_rules": "",
        "habits": "",
        "goals": "",
        "secrets": "",
        "dynamic_summary": "",
        "impression_of_actor": "",
        "preset": "balanced",
        "sliders": dict(BEHAVIOR_PRESETS["balanced"]["sliders"]),
        "autonomy_override": "default",
        "asked_for_space_until": 0,
        "reflection_accumulator": 0,
    }


async def load_sim_profile(conn, branch_id: UUID, sim_id: str) -> dict[str, Any]:
    cursor = await conn.execute(
        """SELECT clothing, behavior_rules, habits, goals, secrets, dynamic_summary, impression_of_actor,
                  preset, sliders, autonomy_override, asked_for_space_until, reflection_accumulator
           FROM townwhisper_sim_profile
           WHERE branch_id = %s AND sim_id = %s""",
        (branch_id, sim_id),
    )
    row = await cursor.fetchone()
    if not row:
        return default_sim_profile(sim_id)
    (
        clothing,
        behavior_rules,
        habits,
        goals,
        secrets,
        dynamic_summary,
        impression,
        preset,
        sliders,
        autonomy_override,
        space_until,
        accumulator,
    ) = row
    base_sliders = dict(BEHAVIOR_PRESETS.get(preset, BEHAVIOR_PRESETS["balanced"])["sliders"])
    if isinstance(sliders, dict):
        base_sliders.update({k: int(v) for k, v in sliders.items() if k in base_sliders})
    return {
        "sim_id": sim_id,
        "clothing": clothing or "",
        "behavior_rules": behavior_rules or "",
        "habits": habits or "",
        "goals": goals or "",
        "secrets": secrets or "",
        "dynamic_summary": dynamic_summary or "",
        "impression_of_actor": impression or "",
        "preset": preset if preset in BEHAVIOR_PRESETS else "balanced",
        "sliders": base_sliders,
        "autonomy_override": autonomy_override or "default",
        "asked_for_space_until": int(space_until or 0),
        "reflection_accumulator": int(accumulator or 0),
    }


async def save_sim_profile(conn, branch_id: UUID, sim_id: str, data: dict[str, Any]) -> dict[str, Any]:
    current = await load_sim_profile(conn, branch_id, sim_id)
    preset = data.get("preset", current["preset"])
    if preset not in BEHAVIOR_PRESETS:
        preset = "balanced"
    sliders = dict(current["sliders"])
    if isinstance(data.get("sliders"), dict):
        for key in ("warmth", "drama", "verbosity", "flirt_openness", "autonomy_drive"):
            if key in data["sliders"]:
                sliders[key] = max(0, min(100, int(data["sliders"][key])))

    updated = {
        "clothing": str(data.get("clothing", current["clothing"]))[:320],
        "behavior_rules": str(data.get("behavior_rules", current["behavior_rules"]))[:600],
        "habits": str(data.get("habits", current["habits"]))[:400],
        "goals": str(data.get("goals", current["goals"]))[:400],
        "secrets": str(data.get("secrets", current["secrets"]))[:400],
        "dynamic_summary": str(data.get("dynamic_summary", current["dynamic_summary"]))[:420],
        "impression_of_actor": str(data.get("impression_of_actor", current["impression_of_actor"]))[:180],
        "preset": preset,
        "sliders": sliders,
        "autonomy_override": data.get("autonomy_override", current["autonomy_override"])
        if data.get("autonomy_override", current["autonomy_override"]) in ("default", "off", "low", "high")
        else "default",
        "asked_for_space_until": int(data.get("asked_for_space_until", current["asked_for_space_until"]) or 0),
        "reflection_accumulator": int(data.get("reflection_accumulator", current["reflection_accumulator"]) or 0),
    }
    await conn.execute(
        """INSERT INTO townwhisper_sim_profile (
               branch_id, sim_id, clothing, behavior_rules, habits, goals, secrets, dynamic_summary, impression_of_actor,
               preset, sliders, autonomy_override, asked_for_space_until, reflection_accumulator, updated_at
           ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, now())
           ON CONFLICT (branch_id, sim_id) DO UPDATE SET
               clothing = EXCLUDED.clothing,
               behavior_rules = EXCLUDED.behavior_rules,
               habits = EXCLUDED.habits,
               goals = EXCLUDED.goals,
               secrets = EXCLUDED.secrets,
               dynamic_summary = EXCLUDED.dynamic_summary,
               impression_of_actor = EXCLUDED.impression_of_actor,
               preset = EXCLUDED.preset,
               sliders = EXCLUDED.sliders,
               autonomy_override = EXCLUDED.autonomy_override,
               asked_for_space_until = EXCLUDED.asked_for_space_until,
               reflection_accumulator = EXCLUDED.reflection_accumulator,
               updated_at = now()""",
        (
            branch_id,
            sim_id,
            updated["clothing"],
            updated["behavior_rules"],
            updated["habits"],
            updated["goals"],
            updated["secrets"],
            updated["dynamic_summary"],
            updated["impression_of_actor"],
            updated["preset"],
            json.dumps(updated["sliders"]),
            updated["autonomy_override"],
            updated["asked_for_space_until"],
            updated["reflection_accumulator"],
        ),
    )
    return {"sim_id": sim_id, **updated}


async def load_ui_settings(conn) -> dict[str, Any]:
    cursor = await conn.execute(
        "SELECT payload FROM townwhisper_runtime_config WHERE config_key = 'ui_settings'"
    )
    row = await cursor.fetchone()
    saved = row[0] if (row and isinstance(row[0], dict)) else {}
    return {**DEFAULT_UI_SETTINGS, **saved}


async def save_ui_settings(conn, updates: dict[str, Any]) -> dict[str, Any]:
    current = await load_ui_settings(conn)
    clean = dict(current)
    if updates.get("theme") in ("dusk", "sunrise", "rain", "paper", "contrast"):
        clean["theme"] = updates["theme"]
    if updates.get("dialogue_size") in ("compact", "standard", "wide", "large"):
        clean["dialogue_size"] = updates["dialogue_size"]
    if updates.get("bubble_duration_mode") in ("auto", "fixed", "manual"):
        clean["bubble_duration_mode"] = updates["bubble_duration_mode"]
    if isinstance(updates.get("bubble_duration_sec"), int):
        clean["bubble_duration_sec"] = max(3, min(30, updates["bubble_duration_sec"]))
    if isinstance(updates.get("font_scale"), int):
        clean["font_scale"] = max(85, min(130, updates["font_scale"]))
    if isinstance(updates.get("bubble_opacity"), int):
        clean["bubble_opacity"] = max(70, min(100, updates["bubble_opacity"]))
    if updates.get("hud_position") in ("top_left", "mid_left", "bottom_left", "top_right", "hidden"):
        clean["hud_position"] = updates["hud_position"]
    if updates.get("effects_mode") in ("full", "subtle", "off"):
        clean["effects_mode"] = updates["effects_mode"]
    if isinstance(updates.get("show_thoughts"), bool):
        clean["show_thoughts"] = updates["show_thoughts"]

    await conn.execute(
        """INSERT INTO townwhisper_runtime_config (config_key, payload, updated_at)
           VALUES ('ui_settings', %s::jsonb, now())
           ON CONFLICT (config_key) DO UPDATE SET payload = EXCLUDED.payload, updated_at = now()""",
        (json.dumps(clean),),
    )
    return clean


RUNTIME_FLAG_KEYS = (
    "gossip_enabled",
    "reflections_enabled",
    "show_thoughts",
    "wickedwhims_enabled",
    "autonomy_cooldown",
    "autonomy_limit",
    "reply_language",
)

SAFE_PROVIDER_KEYS = (
    "preset",
    "model",
    "fast_model",
    "temperature",
    "anti_slop",
    "disable_thinking",
    "call_limit",
)


async def load_runtime_settings(conn) -> dict[str, Any]:
    cursor = await conn.execute(
        "SELECT payload FROM townwhisper_runtime_config WHERE config_key = 'runtime_settings'"
    )
    row = await cursor.fetchone()
    return dict(row[0]) if row and isinstance(row[0], dict) else {}


async def save_runtime_settings(conn, updates: dict[str, Any]) -> dict[str, Any]:
    current = await load_runtime_settings(conn)
    clean = dict(current)
    for key in (*RUNTIME_FLAG_KEYS, *SAFE_PROVIDER_KEYS):
        if key in updates and updates[key] is not None:
            clean[key] = updates[key]
    await conn.execute(
        """INSERT INTO townwhisper_runtime_config (config_key, payload, updated_at)
           VALUES ('runtime_settings', %s::jsonb, now())
           ON CONFLICT (config_key) DO UPDATE SET payload = EXCLUDED.payload, updated_at = now()""",
        (json.dumps(clean),),
    )
    return clean


def apply_runtime_settings(
    saved: dict[str, Any] | None,
    provider: Any,
    runtime_flags: dict[str, Any],
    *,
    presets: dict[str, Any] | None = None,
    call_budget_cls: Any = None,
) -> None:
    if not isinstance(saved, dict):
        return
    for key in RUNTIME_FLAG_KEYS:
        if key in saved and saved[key] is not None:
            runtime_flags[key] = saved[key]
    if provider is None:
        return
    preset = saved.get("preset")
    if isinstance(preset, str) and (presets is None or preset in presets):
        provider.preset = preset
    if isinstance(saved.get("model"), str) and saved["model"]:
        provider.model = saved["model"]
    if "fast_model" in saved and saved["fast_model"] is not None:
        provider.fast_model = saved["fast_model"] or None
    if isinstance(saved.get("temperature"), (int, float)):
        provider.temperature = float(saved["temperature"])
    if isinstance(saved.get("anti_slop"), bool):
        provider.anti_slop = saved["anti_slop"]
    if isinstance(saved.get("disable_thinking"), bool):
        provider.disable_thinking = saved["disable_thinking"]
    if isinstance(saved.get("call_limit"), int) and call_budget_cls is not None:
        provider.budget = call_budget_cls(max(0, min(5000, int(saved["call_limit"]))))


async def store_memory_v2(
    conn,
    *,
    branch_id: UUID,
    actor_sim_id: str,
    sim_id: str,
    summary: str,
    kind: str = "dialogue",
    thought: str = "",
    emotion: str = "neutral",
    importance: int = 2,
    tags: list[str] | None = None,
    witnesses: list[str] | None = None,
    game_minute: int | None = None,
    source_operation_id: UUID | None = None,
    pinned: bool = False,
) -> UUID:
    memory_id = uuid4()
    importance = max(1, min(5, int(importance)))
    await conn.execute(
        """INSERT INTO townwhisper_memory_v2 (
               memory_id, branch_id, actor_sim_id, sim_id, kind, summary, thought,
               emotion, importance, tags, witnesses, game_minute, source_operation_id, pinned
           ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
        (
            memory_id,
            branch_id,
            actor_sim_id,
            sim_id,
            kind,
            summary.strip()[:360],
            (thought or "").strip()[:240],
            emotion or "neutral",
            importance,
            (tags or [])[:4],
            (witnesses or [])[:6],
            game_minute,
            source_operation_id,
            pinned,
        ),
    )
    return memory_id


async def update_memory_v2(conn, branch_id: UUID, memory_id: UUID, summary: str, importance: int) -> bool:
    cursor = await conn.execute(
        """UPDATE townwhisper_memory_v2
           SET summary = %s, importance = %s
           WHERE branch_id = %s AND memory_id = %s AND deleted_at IS NULL
           RETURNING memory_id""",
        (summary.strip()[:360], max(1, min(5, int(importance))), branch_id, memory_id),
    )
    return (await cursor.fetchone()) is not None


async def retrieve_ranked_memories(
    conn,
    *,
    branch_id: UUID,
    actor_sim_id: str,
    sim_id: str,
    query_text: str,
    limit: int = 7,
) -> list[dict[str, Any]]:
    cursor = await conn.execute(
        """SELECT memory_id, kind, summary, thought, emotion, importance, tags, witnesses, pinned, created_at
           FROM townwhisper_memory_v2
           WHERE branch_id = %s AND sim_id = %s
             AND deleted_at IS NULL
             AND (actor_sim_id = %s OR kind IN ('reflection', 'gossip', 'manual'))
           ORDER BY pinned DESC, created_at DESC
           LIMIT 60""",
        (branch_id, sim_id, actor_sim_id),
    )
    rows = await cursor.fetchall()
    terms = tokenize_terms(query_text)
    now = datetime.now(timezone.utc)
    scored: list[tuple[float, dict[str, Any]]] = []
    for mid, kind, summary, thought, emotion, importance, tags, witnesses, pinned, created_at in rows:
        s = score_memory(
            summary=summary,
            tags=tags or [],
            importance=importance,
            pinned=bool(pinned),
            created_at=created_at,
            query_terms=terms,
            now=now,
        )
        item = {
            "memory_id": str(mid),
            "kind": kind,
            "summary": summary,
            "emotion": emotion,
            "importance": int(importance),
            "tags": list(tags or []),
            "witnesses": list(witnesses or []),
            "pinned": bool(pinned),
            "created_at": created_at.isoformat(),
        }
        if thought:
            item["private_thought"] = thought
        scored.append((s, item))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [item for _, item in scored[:limit]]


async def list_memories_v2(
    conn,
    *,
    branch_id: UUID,
    sim_id: str,
    kind: str | None = None,
    query: str = "",
    limit: int = 40,
) -> list[dict[str, Any]]:
    clauses = ["branch_id = %s", "sim_id = %s", "deleted_at IS NULL"]
    params: list[Any] = [branch_id, sim_id]
    if kind and kind != "all":
        clauses.append("kind = %s")
        params.append(kind)
    if query:
        clauses.append("(strpos(lower(summary), lower(%s)) > 0 OR strpos(lower(thought), lower(%s)) > 0)")
        params.extend([query, query])
    params.append(limit)
    cursor = await conn.execute(
        f"""SELECT memory_id, actor_sim_id, kind, summary, thought, emotion, importance,
                   tags, witnesses, pinned, created_at
            FROM townwhisper_memory_v2
            WHERE {' AND '.join(clauses)}
            ORDER BY pinned DESC, created_at DESC
            LIMIT %s""",
        params,
    )
    return [
        {
            "memory_id": str(mid),
            "actor_sim_id": actor,
            "kind": k,
            "summary": summary,
            "thought": thought,
            "emotion": emotion,
            "importance": int(imp),
            "tags": list(tags or []),
            "witnesses": list(witnesses or []),
            "pinned": bool(pinned),
            "created_at": created.isoformat(),
        }
        for mid, actor, k, summary, thought, emotion, imp, tags, witnesses, pinned, created in await cursor.fetchall()
    ]


async def delete_memory_v2(conn, branch_id: UUID, memory_id: UUID) -> bool:
    cursor = await conn.execute(
        """UPDATE townwhisper_memory_v2
           SET deleted_at = now()
           WHERE branch_id = %s AND memory_id = %s AND deleted_at IS NULL
           RETURNING memory_id, source_operation_id""",
        (branch_id, memory_id),
    )
    row = await cursor.fetchone()
    if not row:
        return False
    source_op = row[1]
    if source_op is not None:
        await conn.execute(
            "INSERT INTO townwhisper_forgotten_operation(operation_id) VALUES (%s) ON CONFLICT DO NOTHING",
            (source_op,),
        )
    return True


async def toggle_pin_memory_v2(conn, branch_id: UUID, memory_id: UUID, pinned: bool) -> bool:
    cursor = await conn.execute(
        "UPDATE townwhisper_memory_v2 SET pinned = %s WHERE branch_id = %s AND memory_id = %s AND deleted_at IS NULL RETURNING memory_id",
        (pinned, branch_id, memory_id),
    )
    return (await cursor.fetchone()) is not None


async def forgotten_v2_operation_ids(conn, branch_id: UUID, actor_sim_id: str, sim_id: str) -> set[UUID]:
    cursor = await conn.execute(
        """SELECT DISTINCT source_operation_id
           FROM townwhisper_memory_v2
           WHERE branch_id = %s AND deleted_at IS NOT NULL AND source_operation_id IS NOT NULL
             AND (
                 (actor_sim_id = %s AND sim_id = %s)
                 OR (actor_sim_id = %s AND sim_id = %s)
             )""",
        (branch_id, actor_sim_id, sim_id, sim_id, actor_sim_id),
    )
    return {row[0] for row in await cursor.fetchall() if row[0] is not None}


async def soft_delete_v2_for_operations(
    conn,
    branch_id: UUID,
    actor_sim_id: str,
    sim_id: str,
    operation_ids: list[UUID] | None = None,
    erase_all: bool = False,
) -> int:
    if erase_all:
        cursor = await conn.execute(
            """UPDATE townwhisper_memory_v2
               SET deleted_at = now()
               WHERE branch_id = %s AND deleted_at IS NULL
                 AND (
                     (actor_sim_id = %s AND sim_id = %s)
                     OR (actor_sim_id = %s AND sim_id = %s)
                 )
               RETURNING memory_id""",
            (branch_id, actor_sim_id, sim_id, sim_id, actor_sim_id),
        )
        return len(await cursor.fetchall())
    if not operation_ids:
        return 0
    cursor = await conn.execute(
        """UPDATE townwhisper_memory_v2
           SET deleted_at = now()
           WHERE branch_id = %s AND source_operation_id = ANY(%s) AND deleted_at IS NULL
           RETURNING memory_id""",
        (branch_id, operation_ids),
    )
    return len(await cursor.fetchall())


async def enqueue_gossip(
    conn,
    *,
    branch_id: UUID,
    source_sim_id: str,
    about_sim_id: str,
    target_sim_ids: list[str],
    fact: str,
    current_minute: int,
    delay_minutes: int = 180,
    secret_level: int = 1,
) -> int:
    inserted = 0
    for target in target_sim_ids[:6]:
        if target in (source_sim_id, about_sim_id):
            continue
        await conn.execute(
            """INSERT INTO townwhisper_gossip_queue (
                   gossip_id, branch_id, source_sim_id, about_sim_id, target_sim_id,
                   fact, secret_level, deliver_after_minute, delivered
               ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, false)""",
            (
                uuid4(),
                branch_id,
                source_sim_id,
                about_sim_id,
                target,
                fact.strip()[:180],
                max(0, min(2, int(secret_level))),
                int(current_minute) + max(15, int(delay_minutes)),
            ),
        )
        inserted += 1
    return inserted


async def deliver_due_gossip(conn, branch_id: UUID, sim_id: str, current_minute: int) -> list[dict[str, Any]]:
    cursor = await conn.execute(
        """UPDATE townwhisper_gossip_queue
           SET delivered = true
           WHERE branch_id = %s AND target_sim_id = %s AND delivered = false
             AND deliver_after_minute <= %s
           RETURNING gossip_id, source_sim_id, about_sim_id, fact, created_at""",
        (branch_id, sim_id, int(current_minute)),
    )
    rows = await cursor.fetchall()
    return [
        {
            "gossip_id": str(gid),
            "heard_from": src,
            "about_sim_id": about,
            "fact": fact,
            "created_at": created.isoformat(),
        }
        for gid, src, about, fact, created in rows
    ]


async def list_gossip(conn, branch_id: UUID, limit: int = 30) -> list[dict[str, Any]]:
    cursor = await conn.execute(
        """SELECT gossip_id, source_sim_id, about_sim_id, target_sim_id, fact,
                  secret_level, deliver_after_minute, delivered, created_at
           FROM townwhisper_gossip_queue
           WHERE branch_id = %s
           ORDER BY created_at DESC LIMIT %s""",
        (branch_id, limit),
    )
    return [
        {
            "gossip_id": str(gid),
            "source_sim_id": src,
            "about_sim_id": about,
            "target_sim_id": tgt,
            "fact": fact,
            "secret_level": int(lvl),
            "deliver_after_minute": int(due),
            "delivered": bool(deliv),
            "created_at": created.isoformat(),
        }
        for gid, src, about, tgt, fact, lvl, due, deliv, created in await cursor.fetchall()
    ]


async def load_lot_atmosphere(conn, branch_id: UUID, lot_name: str) -> str:
    if not lot_name:
        return ""
    cursor = await conn.execute(
        "SELECT atmosphere FROM townwhisper_lot_notes WHERE branch_id = %s AND lot_name = %s",
        (branch_id, lot_name[:128]),
    )
    row = await cursor.fetchone()
    return row[0] if row else ""


async def save_lot_atmosphere(conn, branch_id: UUID, lot_name: str, atmosphere: str) -> str:
    cleaned = atmosphere.strip()[:500]
    await conn.execute(
        """INSERT INTO townwhisper_lot_notes (branch_id, lot_name, atmosphere, updated_at)
           VALUES (%s, %s, %s, now())
           ON CONFLICT (branch_id, lot_name) DO UPDATE SET atmosphere = EXCLUDED.atmosphere, updated_at = now()""",
        (branch_id, lot_name.strip()[:128], cleaned),
    )
    return cleaned
