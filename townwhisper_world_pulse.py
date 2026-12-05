"""TownWhisper v3.0 — World Pulse: Time-Silence Awareness, Auto-TownFeed & Town Relationship Graph."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from townwhisper_social import add_comment, create_post, generate_npc_comments, generate_npc_post


def describe_time_gap(last_seen_at: datetime | None, now: datetime | None = None) -> str | None:
    """Translate real/session elapsed time since last exchange into a grounded conversational cue."""
    if last_seen_at is None:
        return "This is your very first recorded conversation with this Sim — greet naturally without inventing shared history."
    now = now or datetime.now(timezone.utc)
    if last_seen_at.tzinfo is None:
        last_seen_at = last_seen_at.replace(tzinfo=timezone.utc)
    minutes = max(0.0, (now - last_seen_at).total_seconds() / 60.0)
    if minutes < 15:
        return "You were just talking moments ago — continue seamlessly, do NOT greet again."
    if minutes < 120:
        return "You spoke earlier today — keep the thread warm and natural."
    if minutes < 1440:
        return "Several hours have passed since you last talked."
    days = int(minutes // 1440)
    if days == 1:
        return "It has been about a day since your last exchange."
    if days <= 6:
        return f"You haven't spoken in {days} days."
    return "It has been a long time since you last spoke — you may subtly acknowledge the silence."


async def maybe_publish_event_post(
    conn,
    *,
    provider,
    branch_id: UUID,
    sim_id: str,
    sim_name: str,
    mood: str,
    traits: list[str],
    location: str,
    turn_result: dict[str, Any],
    commenters: list[dict[str, Any]] | None = None,
    language: str = "ru",
) -> UUID | None:
    """Automatically publish a TownFeed post when a truly major or dramatic moment occurs."""
    importance = int(turn_result.get("importance") or 0)
    gossip_seed = turn_result.get("gossip_seed")
    emotion = turn_result.get("emotion") or "neutral"
    intensity = int(turn_result.get("emotion_intensity") or 1)

    should_post = (importance >= 4) or (bool(gossip_seed) and intensity >= 2)
    if not should_post:
        return None

    hint = gossip_seed or turn_result.get("memory") or turn_result.get("say", "")
    generated = await generate_npc_post(
        provider,
        sim_name=sim_name,
        mood=mood,
        traits=traits,
        location=location,
        event_hint=str(hint)[:200],
        language=language,
    )
    post_id = await create_post(
        conn,
        branch_id=branch_id,
        author_sim_id=sim_id,
        author_name=sim_name,
        author_mood=mood or emotion,
        body=generated["body"],
        location=location,
        is_player=False,
        is_drama=generated["is_drama"] or emotion in ("anger", "embarrassment"),
        likes_count=generated["likes_count"],
    )
    if commenters:
        replies = await generate_npc_comments(
            provider,
            post_author=sim_name,
            post_body=generated["body"],
            commenters=commenters[:2],
            language=language,
        )
        for cm in replies:
            await add_comment(
                conn,
                post_id=post_id,
                author_sim_id=cm["sim_id"],
                author_name=cm["name"],
                author_mood=cm["mood"],
                body=cm["body"],
                is_player=False,
            )
    return post_id


def build_town_graph(
    *,
    actor_sim_id: str,
    actor_name: str,
    contacts: list[dict[str, Any]],
    gossip: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build a compact graph payload (nodes + typed edges) for the Interactive Relationship & Gossip Map."""
    nodes = [
        {
            "id": actor_sim_id,
            "name": actor_name,
            "role": "player",
            "mood": "happy",
        }
    ]
    edges = []
    known_ids = {actor_sim_id}

    for c in contacts[:14]:
        sid = str(c["sim_id"])
        known_ids.add(sid)
        fr = float(c.get("friendship", 0) or 0)
        ro = float(c.get("romance", 0) or 0)
        nodes.append(
            {
                "id": sid,
                "name": c["name"],
                "role": "npc",
                "mood": c.get("mood", "fine"),
                "friendship": round(fr),
                "romance": round(ro),
            }
        )
        if ro >= 15:
            edges.append({"from": actor_sim_id, "to": sid, "kind": "romance", "strength": ro})
        elif fr <= -20:
            edges.append({"from": actor_sim_id, "to": sid, "kind": "rivalry", "strength": abs(fr)})
        else:
            edges.append({"from": actor_sim_id, "to": sid, "kind": "friendship", "strength": max(10, fr)})

    for g in (gossip or [])[:8]:
        src = str(g.get("source_sim_id", ""))
        tgt = str(g.get("target_sim_id", ""))
        if src in known_ids and tgt in known_ids and src != tgt:
            edges.append({"from": src, "to": tgt, "kind": "gossip", "strength": 50, "fact": g.get("fact", "")})

    return {"nodes": nodes, "edges": edges}
