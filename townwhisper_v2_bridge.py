"""TownWhisper v3.0 — Turn Enrichment, Time-Silence Awareness, Reflections, Gossip & Auto-TownFeed Bridge."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from townwhisper_memory_v2 import (
    REFLECTION_IMPORTANCE_THRESHOLD,
    deliver_due_gossip,
    enqueue_gossip,
    list_memories_v2,
    load_lot_atmosphere,
    load_sim_profile,
    retrieve_ranked_memories,
    save_sim_profile,
    store_memory_v2,
)
from townwhisper_prompts import build_turn_payload
from townwhisper_provider import ProviderConfig, request_reflection
from townwhisper_world_pulse import describe_time_gap, maybe_publish_event_post


async def enrich_turn_input(
    conn,
    *,
    branch_id: UUID | None,
    actor_sim_id: str,
    sim_id: str,
    player_message: str,
    game_context: dict[str, Any],
    story_notes: dict[str, str] | None = None,
    previous_turns: list[dict[str, str]] | None = None,
    legacy_memories: list[dict[str, Any]] | None = None,
    last_seen_at: datetime | None = None,
    channel: str = "in_person",
    speech_style: str = "normal",
    autonomous_opening: bool = False,
    plans_allowed: bool = False,
    reply_language: str | None = None,
    game_minute: int = 0,
    gossip_enabled: bool = True,
) -> dict[str, Any]:
    sim_profile = None
    ranked_memories: list[dict[str, Any]] = []
    gossip_heard: list[dict[str, Any]] = []
    lot_atmosphere = ""

    if branch_id is not None:
        sim_profile = await load_sim_profile(conn, branch_id, sim_id)
        ranked_memories = await retrieve_ranked_memories(
            conn,
            branch_id=branch_id,
            actor_sim_id=actor_sim_id,
            sim_id=sim_id,
            query_text=player_message,
            limit=7,
        )
        if gossip_enabled:
            raw_gossip = await deliver_due_gossip(conn, branch_id, sim_id, game_minute)
            gossip_heard = [
                {"fact": item.get("fact", ""), "created_at": item.get("created_at", "")}
                for item in raw_gossip
                if item.get("fact")
            ]
        lot_name = str(game_context.get("location") or "")
        if lot_name:
            lot_atmosphere = await load_lot_atmosphere(conn, branch_id, lot_name)

    merged_memories = [*ranked_memories]
    if legacy_memories:
        seen = {m.get("summary") for m in merged_memories}
        for item in legacy_memories:
            text = item.get("memory") or item.get("recipient_reply")
            if text and text not in seen:
                merged_memories.append(item)

    payload = build_turn_payload(
        player_message=player_message,
        game_context=game_context,
        story_notes=story_notes,
        sim_profile=sim_profile,
        previous_turns=previous_turns,
        memories=merged_memories[:8],
        gossip_heard=gossip_heard,
        lot_atmosphere=lot_atmosphere,
        channel=channel,
        speech_style=speech_style,
        autonomous_opening=autonomous_opening,
        plans_allowed=plans_allowed,
        reply_language=reply_language,
    )
    time_cue = describe_time_gap(last_seen_at)
    if time_cue:
        payload["time_since_last_talk"] = time_cue
    return payload


async def record_turn_consequences(
    conn,
    *,
    branch_id: UUID | None,
    actor_sim_id: str,
    sim_id: str,
    sim_name: str,
    operation_id: UUID,
    turn_result: dict[str, Any],
    game_context: dict[str, Any],
    game_minute: int = 0,
    provider: ProviderConfig | None = None,
    reflections_enabled: bool = True,
    gossip_enabled: bool = True,
    auto_feed_enabled: bool = True,
    gossip_targets: list[str] | None = None,
    language: str = "ru",
) -> None:
    if branch_id is None:
        return

    importance = int(turn_result.get("importance") or 0)
    memory_text = turn_result.get("memory")
    thought = turn_result.get("thought") or ""
    emotion = turn_result.get("emotion") or "neutral"
    tags = turn_result.get("memory_tags") or []
    witnesses = [str(w) for w in (game_context.get("nearby") or [])][:6]

    if memory_text and importance >= 1:
        await store_memory_v2(
            conn,
            branch_id=branch_id,
            actor_sim_id=actor_sim_id,
            sim_id=sim_id,
            summary=memory_text,
            kind="dialogue",
            thought=thought,
            emotion=emotion,
            importance=importance,
            tags=tags,
            witnesses=witnesses,
            game_minute=game_minute,
            source_operation_id=operation_id,
        )

    profile = await load_sim_profile(conn, branch_id, sim_id)
    new_accumulator = int(profile.get("reflection_accumulator") or 0) + importance
    profile_updates: dict[str, Any] = {"reflection_accumulator": new_accumulator}
    if turn_result.get("impression_shift"):
        profile_updates["impression_of_actor"] = turn_result["impression_shift"]
    await save_sim_profile(conn, branch_id, sim_id, profile_updates)

    if gossip_enabled and turn_result.get("gossip_seed") and gossip_targets:
        await enqueue_gossip(
            conn,
            branch_id=branch_id,
            source_sim_id=sim_id,
            about_sim_id=actor_sim_id,
            target_sim_ids=gossip_targets,
            fact=turn_result["gossip_seed"],
            current_minute=game_minute,
            delay_minutes=120,
        )

    if auto_feed_enabled:
        await maybe_publish_event_post(
            conn,
            provider=provider,
            branch_id=branch_id,
            sim_id=sim_id,
            sim_name=sim_name,
            mood=str(game_context.get("mood") or emotion),
            traits=list(game_context.get("personality_traits") or []),
            location=str(game_context.get("location") or ""),
            turn_result=turn_result,
            language=language,
        )

    if reflections_enabled and provider is not None and new_accumulator >= REFLECTION_IMPORTANCE_THRESHOLD:
        recent = await list_memories_v2(conn, branch_id=branch_id, sim_id=sim_id, limit=10)
        reflection = await request_reflection(
            provider,
            sim_name=sim_name,
            existing_summary=profile.get("dynamic_summary", ""),
            recent_memories=recent,
            language=language,
        )
        if reflection:
            await save_sim_profile(
                conn,
                branch_id,
                sim_id,
                {
                    "dynamic_summary": reflection["dynamic_summary"],
                    "impression_of_actor": reflection["impression_of_actor"] or profile.get("impression_of_actor", ""),
                    "reflection_accumulator": 0,
                },
            )
            if reflection.get("diary_entry"):
                await store_memory_v2(
                    conn,
                    branch_id=branch_id,
                    actor_sim_id=actor_sim_id,
                    sim_id=sim_id,
                    summary=reflection["diary_entry"],
                    kind="reflection",
                    importance=4,
                    tags=["diary"],
                    game_minute=game_minute,
                )
