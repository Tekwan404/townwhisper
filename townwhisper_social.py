"""TownWhisper v2.5 — TownFeed Social Network (SulSul-inspired).

Sims post about real events happening in your save, comment on each other's posts
in character, react to drama, and let the player post, like, comment, or jump straight to DM.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any
from uuid import UUID, uuid4

from townwhisper_provider import ProviderConfig, chat_compatible, decode_object, safe_text


async def list_feed(conn, branch_id: UUID, limit: int = 30) -> list[dict[str, Any]]:
    cursor = await conn.execute(
        """SELECT post_id, author_sim_id, author_name, author_mood, body, location,
                  tagged_sims, is_player, is_drama, likes_count, liked_by_player, game_minute, created_at
           FROM townwhisper_social_posts
           WHERE branch_id = %s
           ORDER BY created_at DESC
           LIMIT %s""",
        (branch_id, limit),
    )
    posts = []
    post_ids = []
    for row in await cursor.fetchall():
        pid = row[0]
        post_ids.append(pid)
        posts.append(
            {
                "post_id": str(pid),
                "author_sim_id": row[1],
                "author_name": row[2],
                "author_mood": row[3],
                "body": row[4],
                "location": row[5],
                "tagged_sims": list(row[6] or []),
                "is_player": bool(row[7]),
                "is_drama": bool(row[8]),
                "likes_count": int(row[9]),
                "liked_by_player": bool(row[10]),
                "game_minute": int(row[11]),
                "created_at": row[12].isoformat(),
                "comments": [],
            }
        )

    if post_ids:
        c_cur = await conn.execute(
            """SELECT comment_id, post_id, author_sim_id, author_name, author_mood, body, is_player, created_at
               FROM townwhisper_social_comments
               WHERE post_id = ANY(%s)
               ORDER BY created_at ASC""",
            (post_ids,),
        )
        by_post = {p["post_id"]: p["comments"] for p in posts}
        for cid, pid, sid, name, mood, body, is_pl, created in await c_cur.fetchall():
            target = by_post.get(str(pid))
            if target is not None:
                target.append(
                    {
                        "comment_id": str(cid),
                        "author_sim_id": sid,
                        "author_name": name,
                        "author_mood": mood,
                        "body": body,
                        "is_player": bool(is_pl),
                        "created_at": created.isoformat(),
                    }
                )
    return posts


async def create_post(
    conn,
    *,
    branch_id: UUID,
    author_sim_id: str,
    author_name: str,
    author_mood: str,
    body: str,
    location: str = "",
    tagged_sims: list[str] | None = None,
    is_player: bool = False,
    is_drama: bool = False,
    likes_count: int = 0,
    game_minute: int = 0,
) -> UUID:
    post_id = uuid4()
    await conn.execute(
        """INSERT INTO townwhisper_social_posts (
               post_id, branch_id, author_sim_id, author_name, author_mood, body, location,
               tagged_sims, is_player, is_drama, likes_count, liked_by_player, game_minute
           ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, false, %s)""",
        (
            post_id,
            branch_id,
            author_sim_id,
            author_name[:128],
            (author_mood or "fine")[:32],
            body.strip()[:420],
            (location or "")[:128],
            (tagged_sims or [])[:5],
            is_player,
            is_drama,
            max(0, int(likes_count)),
            int(game_minute),
        ),
    )
    return post_id


async def add_comment(
    conn,
    *,
    post_id: UUID,
    author_sim_id: str,
    author_name: str,
    author_mood: str,
    body: str,
    is_player: bool = False,
) -> UUID:
    comment_id = uuid4()
    await conn.execute(
        """INSERT INTO townwhisper_social_comments (
               comment_id, post_id, author_sim_id, author_name, author_mood, body, is_player
           ) VALUES (%s, %s, %s, %s, %s, %s, %s)""",
        (comment_id, post_id, author_sim_id, author_name[:128], (author_mood or "fine")[:32], body.strip()[:280], is_player),
    )
    return comment_id


async def toggle_like(conn, branch_id: UUID, post_id: UUID) -> dict[str, Any] | None:
    cursor = await conn.execute(
        """UPDATE townwhisper_social_posts
           SET liked_by_player = NOT liked_by_player,
               likes_count = GREATEST(0, likes_count + CASE WHEN liked_by_player THEN -1 ELSE 1 END)
           WHERE branch_id = %s AND post_id = %s
           RETURNING likes_count, liked_by_player""",
        (branch_id, post_id),
    )
    row = await cursor.fetchone()
    if not row:
        return None
    return {"likes_count": int(row[0]), "liked_by_player": bool(row[1])}


def _generate_npc_social_sync(
    config: ProviderConfig,
    *,
    mode: str,
    context_payload: dict[str, Any],
    language: str = "ru",
) -> dict[str, Any] | None:
    lang = "Russian" if language == "ru" else "English"
    if mode == "post":
        system = (
            f"You write a short, authentic social-media post for a Sims 4 town feed (like SulSul) in {lang}. "
            "No AI cliches, no hashtags overload (at most 1 subtle tag or none), natural everyday voice shaped by mood and traits. "
            'Return JSON: {"body": "15 to 260 chars", "is_drama": true|false, "initial_likes": 1..18}.'
        )
    else:
        system = (
            f"You write 1 to 2 short, distinct in-character comments from town Sims reacting to a social post in {lang}. "
            "Each Sim reacts according to their mood, traits, and relationship with the author (support, tease, gossip, or shade). "
            'Return JSON: {"comments": [{"sim_id": "...", "name": "...", "mood": "...", "body": "5 to 160 chars"}]}.'
        )
    body = {
        "model": config.background_model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps(context_payload, ensure_ascii=False)},
        ],
        "temperature": 0.82,
        "max_tokens": 450,
        "response_format": {"type": "json_object"},
    }
    if config.disable_thinking:
        body["thinking"] = {"type": "disabled"}
    result = decode_object(chat_compatible(config, body))
    return result


async def generate_npc_post(
    config: ProviderConfig | None,
    *,
    sim_name: str,
    mood: str,
    traits: list[str],
    location: str,
    event_hint: str,
    language: str = "ru",
) -> dict[str, Any]:
    """Generate an in-character NPC TownFeed post with clean local fallback."""
    if config is not None:
        try:
            res = await asyncio.wait_for(
                asyncio.to_thread(
                    _generate_npc_social_sync,
                    config,
                    mode="post",
                    context_payload={
                        "author": sim_name,
                        "mood": mood,
                        "traits": traits[:6],
                        "location": location,
                        "recent_event": event_hint,
                    },
                    language=language,
                ),
                timeout=min(20, config.timeout),
            )
            text = res.get("body") if isinstance(res, dict) else None
            if isinstance(text, str) and 4 <= len(text.strip()) <= 400 and safe_text(text):
                return {
                    "body": text.strip(),
                    "is_drama": bool(res.get("is_drama")),
                    "likes_count": max(1, min(35, int(res.get("initial_likes") or 3))),
                }
        except Exception:
            pass

    # Clean, non-slop local fallback if offline/DEV
    fallback = f"День сегодня странный… особенно после того, что случилось в «{location or 'городе'}»."
    if event_hint:
        fallback = f"{event_hint[:180]}"
    return {"body": fallback, "is_drama": False, "likes_count": 2}


async def generate_npc_comments(
    config: ProviderConfig | None,
    *,
    post_author: str,
    post_body: str,
    commenters: list[dict[str, Any]],
    language: str = "ru",
) -> list[dict[str, Any]]:
    """Generate 1–2 realistic NPC comments on a post."""
    if not commenters:
        return []
    picks = commenters[:2]
    if config is not None:
        try:
            res = await asyncio.wait_for(
                asyncio.to_thread(
                    _generate_npc_social_sync,
                    config,
                    mode="comments",
                    context_payload={
                        "post_author": post_author,
                        "post_body": post_body,
                        "commenters": picks,
                    },
                    language=language,
                ),
                timeout=min(20, config.timeout),
            )
            rows = res.get("comments") if isinstance(res, dict) else None
            if isinstance(rows, list):
                valid = []
                for item in rows[:2]:
                    if (
                        isinstance(item, dict)
                        and isinstance(item.get("body"), str)
                        and item["body"].strip()
                        and safe_text(item["body"])
                    ):
                        valid.append(
                            {
                                "sim_id": str(item.get("sim_id") or picks[0]["sim_id"]),
                                "name": str(item.get("name") or picks[0]["name"]),
                                "mood": str(item.get("mood") or picks[0].get("mood", "fine")),
                                "body": item["body"].strip()[:240],
                            }
                        )
                if valid:
                    return valid
        except Exception:
            pass

    first = picks[0]
    return [
        {
            "sim_id": str(first["sim_id"]),
            "name": str(first["name"]),
            "mood": str(first.get("mood", "fine")),
            "body": "Ого, расскажешь подробности при встрече!" if language == "ru" else "Whoa, tell me everything next time we meet!",
        }
    ]
