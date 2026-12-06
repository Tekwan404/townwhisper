import re
from uuid import UUID

import psycopg

from mod.townwhisper_invitation_text import UNCONFIRMED_PHONE_ACTION
from townwhisper_memory_v2 import soft_delete_v2_for_operations


PAIR_SCOPE = "request->>'branch_id' = %s AND request->>'actor_sim_id' = %s AND request->>'sim_id' = %s"
PHONE_ACTIVITY = """
    SELECT request->>'sim_id' AS contact, created_at AS sent_at, operation_id, 1 AS position, response->>'reply' AS preview
    FROM phase0_turn WHERE request->>'channel' = 'phone'
      AND request->>'branch_id' = %(branch_text)s AND request->>'actor_sim_id' = %(actor)s
    UNION ALL
    SELECT sim_id, delivered_at, operation_id, 2, message
    FROM townwhisper_promise WHERE branch_id = %(branch)s AND actor_sim_id = %(actor)s
      AND delivered_at IS NOT NULL AND message IS NOT NULL
"""


async def lock_pair(conn, branch, actor, recipient):
    pair = ":".join((str(branch), *sorted((actor, recipient))))
    await conn.execute("SELECT pg_advisory_lock(hashtext(%s), 31459)", (pair,))


async def erase_pair(conn, branch, actor, recipient, mode, operation_id=None):
    key = str(branch), actor, recipient, str(branch), recipient, actor
    pair_scope = f"({PAIR_SCOPE}) OR ({PAIR_SCOPE})"
    if mode == "last":
        scope = f"operation_id = (SELECT operation_id FROM phase0_turn WHERE {pair_scope} ORDER BY created_at DESC, operation_id DESC LIMIT 1)"
    elif mode == "entry":
        scope = f"({pair_scope}) AND operation_id = %s"
        key = (*key, operation_id)
    else:
        scope = pair_scope
    async with conn.transaction():
        cursor = await conn.execute(f"DELETE FROM phase0_turn WHERE {scope} RETURNING operation_id", key)
        ids = [row[0] for row in await cursor.fetchall()]
        if mode == "pair":
            cursor = await conn.execute(f"DELETE FROM townwhisper_turn_job WHERE {pair_scope} RETURNING operation_id", key)
            ids = list(set(ids) | {row[0] for row in await cursor.fetchall()})
        elif ids:
            await conn.execute("DELETE FROM townwhisper_turn_job WHERE operation_id = ANY(%s)", (ids,))
        if ids:
            await conn.execute(
                "INSERT INTO townwhisper_forgotten_operation(operation_id) SELECT unnest(%s::uuid[]) ON CONFLICT DO NOTHING",
                (ids,),
            )
        if mode == "pair":
            await soft_delete_v2_for_operations(conn, branch, actor, recipient, erase_all=True)
        else:
            op_list = list(ids)
            if mode == "entry" and operation_id is not None and operation_id not in op_list:
                op_list.append(operation_id)
            if op_list:
                await soft_delete_v2_for_operations(conn, branch, actor, recipient, operation_ids=op_list)
    return len(ids)


async def recall_events(conn, branch, actor, recipient):
    cursor = await conn.execute(
        f"""WITH events AS (
                SELECT request->>'prompt' AS prompt, response->>'reply' AS reply, response->>'memory' AS summary,
                       p.kind, p.status, p.receipt_result,
                       COALESCE(NULLIF(response->>'action', 'none'), response->'world_command'->>'intent') AS action,
                       t.action_outcome,
                       COALESCE(p.delivered_at, t.created_at) AS happened_at, t.operation_id,
                       CASE WHEN p.kind = 'visit' AND p.status = 'fulfilled' THEN 0
                            WHEN p.kind IS NOT NULL OR t.action_outcome IS NOT NULL THEN 1 ELSE 2 END AS category
                FROM phase0_turn AS t LEFT JOIN townwhisper_promise p USING (operation_id)
                WHERE {PAIR_SCOPE} AND (response->>'memory' IS NOT NULL OR t.action_outcome IS NOT NULL)
                  AND NOT EXISTS (SELECT 1 FROM townwhisper_forgotten_operation f WHERE f.operation_id = t.operation_id)
            ), ranked AS (
                SELECT *, row_number() OVER (PARTITION BY category ORDER BY happened_at DESC, operation_id DESC) AS category_rank
                FROM events
            )
            SELECT prompt, reply, summary, kind, status, receipt_result, action, action_outcome FROM ranked
            ORDER BY category_rank, category LIMIT 3""",
        (str(branch), actor, recipient),
    )
    memories = []
    for prompt, reply, summary, kind, status, receipt, action, action_outcome in await cursor.fetchall():
        memory = {"player_message": prompt, "recipient_reply": reply, "provenance": "dialogue_note"}
        if summary:
            memory["memory"] = summary
        if kind:
            # Older confirmed rows predate the explicit receipt columns.
            receipt = receipt or {("visit", "fulfilled"): "arrived", ("phone_message", "fulfilled"): "message_shown",
                                  ("date", "handed_off"): "date_queued"}.get((kind, status))
            memory.update(event_kind=kind, outcome=receipt or status,
                          provenance="game_receipt" if receipt else "scheduler")
        if action_outcome:
            memory.update(action=action, action_outcome=action_outcome)
            if not kind:
                memory["provenance"] = "game_receipt"
        memories.append(memory)
    return memories


async def store_action_receipt(conn, receipt):
    cursor = await conn.execute(
        f"""UPDATE phase0_turn SET action_outcome = %s
            WHERE operation_id = %s AND {PAIR_SCOPE}
              AND (
                  (response->>'action' = %s AND request->>'channel' IS NULL
                   AND COALESCE(request->>'speech_style', 'normal') IN ('normal', 'shout'))
                  OR (response->'world_command'->>'intent' = %s
                      AND COALESCE(request->>'speech_style', 'normal') IN ('normal', 'shout'))
              )
              AND (action_outcome IS NULL OR action_outcome = %s
                   OR (action_outcome = 'queued' AND %s IN ('started', 'fulfilled', 'unfulfilled', 'rejected'))
                   OR (action_outcome = 'started' AND %s IN ('fulfilled', 'unfulfilled', 'rejected')))
            RETURNING action_outcome""",
        (receipt.outcome, receipt.operation_id, str(receipt.branch_id), receipt.actor_sim_id, receipt.sim_id,
         receipt.action, receipt.action, receipt.outcome, receipt.outcome, receipt.outcome),
    )
    row = await cursor.fetchone()
    return row[0] if row else None


async def read_memory(
    conn: psycopg.AsyncConnection, branch: UUID, actor: str, recipient: str,
    words: list[str], limit: int,
) -> list[dict[str, str]]:
    cursor = await conn.execute(
        f"""SELECT CASE WHEN t.request->>'channel' = 'phone' AND t.request->>'autonomous' = 'true'
                         THEN '' ELSE t.request->>'prompt' END, t.response->>'reply'
            FROM phase0_turn AS t WHERE {PAIR_SCOPE} AND (
                cardinality(%s::text[]) = 0 OR EXISTS (
                    SELECT 1 FROM unnest(%s::text[]) AS words(word)
                    WHERE strpos(lower(t.request->>'prompt'), lower(words.word)) > 0
                       OR strpos(lower(t.response->>'reply'), lower(words.word)) > 0
                       OR strpos(lower(t.response->>'memory'), lower(words.word)) > 0
                )
            )
              AND NOT EXISTS (SELECT 1 FROM townwhisper_forgotten_operation f WHERE f.operation_id = t.operation_id)
            ORDER BY t.created_at DESC, t.operation_id DESC LIMIT %s""",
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


async def read_entries(conn, branch, actor, recipient, query, offset, moments=False):
    confirmed = "AND p.kind = 'visit' AND p.status = 'fulfilled'" if moments else ""
    occurred_at = "COALESCE(p.delivered_at, t.created_at)" if moments else "t.created_at"
    cursor = await conn.execute(
        f"""SELECT t.operation_id, request->>'prompt', response->>'reply', response->>'memory',
                   request->>'actor_sim_id', COALESCE(request->>'channel', 'in_person'),
                   request->>'autonomous' = 'true', p.status, p.subject, p.kind,
                   CASE WHEN t.action_outcome IS NOT NULL
                        THEN COALESCE(NULLIF(response->>'action', 'none'), response->'world_command'->>'intent') END,
                   t.action_outcome,
                   {occurred_at} AS occurred_at
            FROM phase0_turn AS t LEFT JOIN townwhisper_promise p USING (operation_id)
            WHERE (({PAIR_SCOPE}) OR ({PAIR_SCOPE})) {confirmed} AND (
                %s = '' OR strpos(lower(request->>'prompt'), lower(%s)) > 0
                    OR strpos(lower(response->>'reply'), lower(%s)) > 0
                    OR strpos(lower(response->>'memory'), lower(%s)) > 0
                    OR strpos(lower(p.subject), lower(%s)) > 0
            ) ORDER BY occurred_at DESC, t.operation_id DESC LIMIT 7 OFFSET %s""",
        (str(branch), actor, recipient, str(branch), recipient, actor, query, query, query, query, query, offset),
    )
    return [{"operation_id": operation, "player_message": prompt, "recipient_reply": reply,
             "memory": memory, "actor_sim_id": source, "channel": channel, "autonomous": bool(autonomous),
             "promise_status": status, "promise_subject": subject, "promise_kind": kind,
             "action": action, "action_outcome": action_outcome, "occurred_at": happened.isoformat()}
            for operation, prompt, reply, memory, source, channel, autonomous, status, subject, kind,
            action, action_outcome, happened in await cursor.fetchall()]


async def read_phone_thread(conn, branch, actor, recipient, details=False, include_operations=False):
    cursor = await conn.execute(
        f"""WITH conversation AS (
                SELECT operation_id, created_at AS sent_at, request->>'actor_sim_id' AS actor,
                       request->>'sim_id' AS recipient, request->>'prompt' AS prompt,
                       response->>'reply' AS reply, request->>'autonomous' = 'true' AS autonomous,
                       response->>'source' AS source,
                       COALESCE(response->'invitation'->>'summary',
                           CASE response->'invitation'->>'decision'
                                WHEN 'declined' THEN 'Приглашение отклонено'
                                WHEN 'needs_time' THEN 'Уточнение времени' END) AS card,
                       response->'invitation'->>'system_reason' AS system_reason,
                       (response->'plan' IS NOT NULL OR response->'world_command'->>'intent' = 'visit_with_group') AS has_model_plan,
                       request->>'kind' AS card_kind,
                       CASE WHEN request->>'phone_relationships' = 'true' AND request->>'autonomous' IS NULL
                           AND response->>'source' = 'model'
                       THEN jsonb_build_object(
                           'friendship_delta', coalesce(response->'friendship_delta', '0'::jsonb),
                           'romance_delta', coalesce(response->'romance_delta', '0'::jsonb))
                       END AS effect
                FROM phase0_turn WHERE request->>'channel' = 'phone' AND (({PAIR_SCOPE}) OR ({PAIR_SCOPE}))
            ), messages AS (
                SELECT operation_id, sent_at, actor AS sender, prompt AS body, 0 AS position, source,
                       NULL::text AS card, NULL::text AS card_kind, actor AS original_actor, NULL::jsonb AS effect, false AS has_model_plan, NULL::text AS system_reason
                FROM conversation WHERE autonomous IS DISTINCT FROM true
                UNION ALL
                SELECT operation_id, sent_at, recipient, reply, 1, source, card, card_kind, actor, effect, has_model_plan, system_reason FROM conversation
                UNION ALL
                SELECT operation_id, delivered_at, sim_id, message, 2, NULL::text,
                       CASE receipt_result
                           WHEN 'arrived' THEN 'Сим на участке'
                           WHEN 'visit_unavailable' THEN 'Визит сорвался'
                           WHEN 'date_queued' THEN 'Игра приняла выбор места'
                           WHEN 'date_unavailable' THEN 'Игра не открыла выбор места'
                           WHEN 'date_ended' THEN 'Свидание завершилось'
                           WHEN 'date_unconfirmed' THEN 'Итог свидания не подтверждён'
                       END, kind, actor_sim_id, NULL::jsonb, false,
                       CASE WHEN receipt_result IN ('date_ended', 'date_unconfirmed', 'date_unavailable')
                                 OR (receipt_result = 'visit_unavailable' AND receipt_reason IN ('game_rejected', 'arrival_timeout', 'guest_unavailable'))
                            THEN message END
                FROM townwhisper_promise WHERE branch_id = %s AND actor_sim_id = %s AND sim_id = %s
                    AND delivered_at IS NOT NULL AND message IS NOT NULL
            )
            SELECT sender, body, sent_at, source, card, card_kind, operation_id, position, original_actor, effect, has_model_plan, system_reason
            FROM messages ORDER BY sent_at DESC, operation_id DESC, position DESC LIMIT 12""",
        (str(branch), actor, recipient, str(branch), recipient, actor, branch, actor, recipient),
    )
    messages = []
    for sender, body, sent_at, source, card, card_kind, operation, position, original_actor, effect, has_model_plan, system_reason in reversed(await cursor.fetchall()):
        outgoing = sender == actor
        if details and card and body and "\n" + card in body:
            body = body.split("\n" + card, 1)[0]
        if details and system_reason:
            body = ""
        message = {"outgoing": outgoing, "body": body}
        if details:
            if card:
                title = "Свидание" if card_kind == "date" else "В гости"
                card = title + " · " + card.removeprefix("Договорились: ")
                if system_reason and system_reason not in card:
                    card = card + " · " + system_reason
            elif system_reason:
                card = system_reason
            elif position == 1 and source == "model" and not has_model_plan and UNCONFIRMED_PHONE_ACTION.search(body):
                card = "Без подтверждённого плана"
            message.update(sent_at=sent_at.isoformat(), card=card,
                           status=("read" if source == "model" else "delivered") if outgoing else None)
        if include_operations and position in (0, 1):
            message["operation_id"] = operation
            if effect and original_actor == actor and any(effect.values()):
                message["relationship_effect"] = effect
            if outgoing:
                message["status"] = "delivered"
        messages.append(message)
    return messages

async def read_phone_inbox(conn, branch, actor, details=False):
    cursor = await conn.execute(f"""
        WITH activity AS ({PHONE_ACTIVITY}), latest AS (
            SELECT DISTINCT ON (contact) contact, sent_at, operation_id, position, preview FROM activity
            ORDER BY contact, sent_at DESC, operation_id DESC, position DESC
        )
        SELECT contact, (seen.operation_id, seen.position) IS DISTINCT FROM (latest.operation_id, latest.position),
               latest.sent_at, preview
        FROM latest LEFT JOIN townwhisper_phone_seen seen
          ON seen.branch_id = %(branch)s AND seen.actor_sim_id = %(actor)s AND seen.sim_id = latest.contact
        ORDER BY latest.sent_at DESC, latest.operation_id DESC, latest.position DESC LIMIT 100
    """, {"branch": branch, "branch_text": str(branch), "actor": actor})
    threads = []
    for contact, unread, sent_at, preview in await cursor.fetchall():
        row = {"sim_id": contact, "unread": unread}
        if details:
            row.update(sent_at=sent_at.isoformat(), preview=" ".join((preview or "").split())[:100])
        threads.append(row)
    return threads


async def phone_activity_cursor(conn, branch, actor, recipient):
    cursor = await conn.execute(f"""
        WITH activity AS ({PHONE_ACTIVITY})
        SELECT operation_id, position FROM activity WHERE contact = %(recipient)s
        ORDER BY sent_at DESC, operation_id DESC, position DESC LIMIT 1
    """, {"branch": branch, "branch_text": str(branch), "actor": actor, "recipient": recipient})
    row = await cursor.fetchone()
    return row and f"{row[0].hex}.{row[1]}"


async def mark_phone_thread_seen(conn, branch, actor, recipient, expected=None):
    await conn.execute(f"""
        WITH activity AS ({PHONE_ACTIVITY}), latest AS (
            SELECT contact, operation_id, position FROM activity WHERE contact = %(recipient)s
            ORDER BY sent_at DESC, operation_id DESC, position DESC LIMIT 1
        )
        INSERT INTO townwhisper_phone_seen (branch_id, actor_sim_id, sim_id, operation_id, position)
        SELECT %(branch)s, %(actor)s, contact, operation_id, position FROM latest
        WHERE %(expected)s::text IS NULL
            OR replace(operation_id::text, '-', '') || '.' || position = %(expected)s
        ON CONFLICT (branch_id, actor_sim_id, sim_id)
        DO UPDATE SET operation_id = EXCLUDED.operation_id, position = EXCLUDED.position
    """, {"branch": branch, "branch_text": str(branch), "actor": actor,
          "recipient": recipient, "expected": expected})
