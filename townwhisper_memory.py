import re
from uuid import UUID

import psycopg


PAIR_SCOPE = "request->>'branch_id' = %s AND request->>'actor_sim_id' = %s AND request->>'sim_id' = %s"


async def read_memory(
    conn: psycopg.AsyncConnection, branch: UUID, actor: str, recipient: str,
    words: list[str], limit: int,
) -> list[dict[str, str]]:
    cursor = await conn.execute(
        f"""SELECT request->>'prompt', response->>'reply'
            FROM phase0_turn WHERE {PAIR_SCOPE} AND (
                cardinality(%s::text[]) = 0 OR EXISTS (
                    SELECT 1 FROM unnest(%s::text[]) AS words(word)
                    WHERE strpos(lower(request->>'prompt'), lower(words.word)) > 0
                       OR strpos(lower(response->>'reply'), lower(words.word)) > 0
                )
            ) ORDER BY created_at DESC, operation_id DESC LIMIT %s""",
        (str(branch), actor, recipient, words, words, limit),
    )
    return [{"player_message": prompt, "recipient_reply": reply} for prompt, reply in await cursor.fetchall()]


async def read_profile(conn: psycopg.AsyncConnection, branch: UUID, actor: str, recipient: str) -> dict | None:
    cursor = await conn.execute(
        f"""SELECT request->'game_context' FROM phase0_turn
            WHERE {PAIR_SCOPE} AND request->'game_context' IS NOT NULL
            ORDER BY created_at DESC, operation_id DESC LIMIT 1""",
        (str(branch), actor, recipient),
    )
    row = await cursor.fetchone()
    return row[0] if row else None


def memory_terms(message: str) -> list[str]:
    stop_words = {"привет", "давай", "почему", "когда", "можешь", "расскажи", "помнишь", "hello", "about", "remember"}
    words = re.findall(r"[^\W\d_]{4,}", message.casefold())
    return [word for word in dict.fromkeys(words) if word not in stop_words][:4]
