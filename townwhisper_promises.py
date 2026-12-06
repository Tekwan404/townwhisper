from typing import Literal
from uuid import UUID

from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field

from townwhisper_memory import PHONE_ACTIVITY


class PromisePlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["visit", "phone_message"]
    with_role: Literal["player"]
    in_minutes: int = Field(strict=True, ge=5, le=1440)
    subject: str = Field(min_length=1, max_length=160)


class PromiseScope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    branch_id: UUID
    actor_sim_id: str = Field(pattern=r"^[0-9]{1,20}$")


class PromisePoll(PromiseScope):
    game_minute: int = Field(strict=True, ge=0, le=1_000_000_000)


    invitations: bool = True
    legacy: bool = True
    include_dates: bool = True


class DateClaim(PromiseScope):
    sim_id: str = Field(pattern=r"^[0-9]{1,20}$")
    game_minute: int = Field(strict=True, ge=0, le=1_000_000_000)


class PromiseReceipt(PromiseScope):
    operation_id: UUID
    result: Literal["message_shown", "visit_unavailable", "sim_unavailable", "arrived", "date_unavailable", "date_queued", "date_ended", "date_unconfirmed"]
    reason: Literal["host_away", "same_household", "guest_busy", "guest_unavailable", "game_rejected", "arrival_timeout", "age", "already_here", "observation_unavailable"] | None = None
    confirm: bool = False
    game_queued: bool = False
    started: bool = False
    visit_sms_limit: int = Field(default=0, strict=True, ge=0, le=12)


VISIT_FAILURES = {
    "host_away": "Не застал тебя дома. Давай перенесём встречу?",
    "same_household": "Мы живём вместе. Давай встретимся дома без приглашения.",
    "guest_busy": "Не смогу зайти, я на работе. Давай перенесём встречу?",
    "guest_unavailable": "Не смогу прийти. Сейчас этот сим недоступен.",
    "already_here": "Я уже на участке. Подойди ко мне, когда освободишься.",
    "game_rejected": "Не получилось начать визит. Игра отклонила приглашение.",
    "arrival_timeout": "Не получилось добраться. Сим не появился на участке.",
}


async def store_promise(conn, request, response):
    plan = response.plan
    russian = any("а" <= char <= "я" for char in request.prompt.casefold())
    if plan.kind == "visit":
        intro = "Извини, сегодня не получится зайти. Наш уговор: " if russian else "Sorry, I couldn't come by. We agreed on: "
    else:
        intro = "Помню наш уговор. Давай вернёмся к нему: " if russian else "I remember our agreement: "
    await conn.execute(
        """INSERT INTO townwhisper_promise
           (operation_id, branch_id, actor_sim_id, sim_id, kind, subject, due_minute, message)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
        (request.operation_id, request.branch_id, request.actor_sim_id, request.sim_id, plan.kind,
         plan.subject, request.game_minute + plan.in_minutes,
         intro + plan.subject),
    )


async def claim_due(conn, request):
    branch, actor, now = request.branch_id, request.actor_sim_id, request.game_minute
    # Expired visits leave a receipt in history without starting a second visit.
    await conn.execute(
        """UPDATE townwhisper_promise SET status = 'unfulfilled',
               delivered_at = CASE WHEN kind = 'visit' AND place = 'home' THEN clock_timestamp() ELSE delivered_at END,
               message = CASE WHEN kind = 'visit' AND place = 'home' THEN
                   CASE WHEN status = 'claimed' THEN 'Игра не подтвердила визит. Давай договоримся заново.'
                        ELSE 'В договорённое время встретиться не получилось. Давай перенесём?' END
                   ELSE message END
           WHERE branch_id = %s AND actor_sim_id = %s
             AND ((place IS NOT NULL AND %s) OR (place IS NULL AND %s))
             AND ((status = 'pending' AND due_minute < %s - 180)
                  OR (status = 'claimed' AND claim_minute < %s - 15))""",
        (branch, actor, request.invitations, request.legacy, now, now),
    )
    cursor = await conn.execute(
        """UPDATE townwhisper_promise SET status = 'claimed', claim_minute = %s
           WHERE operation_id = (
               SELECT operation_id FROM townwhisper_promise
               WHERE branch_id = %s AND actor_sim_id = %s AND status = 'pending' AND due_minute <= %s
                 AND (kind <> 'date' OR %s)
                 AND ((place IS NOT NULL AND %s) OR (place IS NULL AND %s))
               ORDER BY due_minute, operation_id LIMIT 1 FOR UPDATE SKIP LOCKED
           ) RETURNING operation_id, sim_id, kind, subject, message, place,
                     (SELECT request->>'structured' = 'true' FROM phase0_turn WHERE operation_id = townwhisper_promise.operation_id),
                     (SELECT request->'companions' FROM phase0_turn WHERE operation_id = townwhisper_promise.operation_id)""",
        (now, branch, actor, now, request.include_dates, request.invitations, request.legacy),
    )
    row = await cursor.fetchone()
    if not row:
        return None
    promise = dict(zip(("operation_id", "sim_id", "kind", "subject", "message", "place", "structured"), row[:7]))
    if row[7]:
        promise["companions"] = row[7]
    return promise


async def due_date(conn, branch, actor, sim_id, minute, claim=False):
    selector = """
        SELECT operation_id FROM townwhisper_promise
        WHERE branch_id = %s AND actor_sim_id = %s AND sim_id = %s
          AND kind = 'date' AND status = 'pending' AND due_minute BETWEEN %s - 180 AND %s
        ORDER BY due_minute, operation_id LIMIT 1
    """
    params = (branch, actor, sim_id, minute, minute)
    if claim:
        cursor = await conn.execute("""
            UPDATE townwhisper_promise SET status = 'claimed', claim_minute = %s
            WHERE operation_id = (""" + selector + """ FOR UPDATE SKIP LOCKED)
            RETURNING operation_id, place,
                      (SELECT request->>'structured' = 'true' FROM phase0_turn WHERE operation_id = townwhisper_promise.operation_id)
        """, (minute, *params))
    else:
        cursor = await conn.execute(selector, params)
    row = await cursor.fetchone()
    if claim:
        return ({"operation_id": row[0], "place": row[1], **({"structured": True} if row[2] else {})}
                if row else None)
    return row is not None


async def record_receipt(conn, request):
    if request.game_queued:
        await conn.execute("""
            SELECT t.operation_id FROM phase0_turn t JOIN townwhisper_promise p USING (operation_id)
            WHERE t.operation_id = %s AND p.branch_id = %s AND p.actor_sim_id = %s
              AND t.request->>'structured' = 'true'
            FOR UPDATE OF t
            """, (request.operation_id, request.branch_id, request.actor_sim_id))
    visit_sms = request.result == "arrived" and request.visit_sms_limit > 0
    if visit_sms:
        await conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s), 31460)",
                           (f"{request.branch_id}:{request.actor_sim_id}",))
    date_failure = {
        "age": "На свидание могут пойти только молодые взрослые и старше.",
        "host_away": "Не получилось начать встречу на выбранном участке.",
        "guest_busy": "Я сейчас на работе. Давай перенесём свидание.",
        "guest_unavailable": "Этот сим сейчас недоступен для встречи.",
        "observation_unavailable": "Встречу нельзя подтвердить. Попробуйте договориться заново.",
    }.get(request.reason, "Игра не открыла выбор места.")
    visit_failure = VISIT_FAILURES.get(request.reason or ("guest_unavailable" if request.result == "sim_unavailable" else ""))
    cursor = await conn.execute(
        """WITH receipt(result, visit_failure, date_failure) AS (VALUES (%s::text, %s::text, %s::text))
           UPDATE townwhisper_promise
           SET receipt_result = receipt.result, receipt_reason = %s,
               status = CASE WHEN (kind = 'phone_message' AND receipt.result = 'message_shown')
                                   OR (place IS NOT NULL AND kind = 'visit' AND receipt.result = 'arrived')
                                   OR (kind = 'date' AND receipt.result = 'date_ended')
                             THEN 'fulfilled'
                             WHEN kind = 'date' AND receipt.result = 'date_queued' THEN 'handed_off'
                             ELSE 'unfulfilled' END,
               message = CASE WHEN kind = 'visit' AND receipt.result = 'arrived'
                              THEN 'Уже на участке. Увидимся!'
                              WHEN kind = 'visit' AND receipt.result IN ('visit_unavailable', 'sim_unavailable')
                              THEN coalesce(receipt.visit_failure, message)
                              WHEN kind = 'date' AND receipt.result = 'date_queued'
                              THEN 'Давай выберем место в окне игры.'
                              WHEN kind = 'date' AND receipt.result IN ('date_unavailable', 'sim_unavailable')
                              THEN receipt.date_failure
                              WHEN receipt.result = 'date_ended' THEN 'Игра подтвердила завершение свидания.'
                              WHEN receipt.result = 'date_unconfirmed' THEN 'Игра не подтвердила итог свидания.'
                              ELSE message END,
               delivered_at = CASE WHEN (kind = 'phone_message' AND receipt.result = 'message_shown')
                                     OR (kind = 'visit' AND receipt.result IN ('arrived', 'visit_unavailable'))
                                     OR (kind = 'visit' AND place = 'home' AND receipt.result = 'sim_unavailable')
                                     OR (kind = 'date' AND receipt.result IN ('date_queued', 'date_unavailable', 'date_ended', 'date_unconfirmed'))
                                   THEN clock_timestamp() END
           FROM receipt
           WHERE branch_id = %s AND actor_sim_id = %s AND operation_id = %s
             AND (status = 'claimed' OR (status = 'handed_off'
                 AND receipt.result IN ('date_ended', 'date_unconfirmed')))
             AND (receipt.result = 'sim_unavailable'
                  OR (kind = 'phone_message' AND receipt.result = 'message_shown')
                  OR (kind = 'visit' AND (receipt.result = 'visit_unavailable' OR
                                          (place IS NOT NULL AND receipt.result = 'arrived')))
                  OR (kind = 'date' AND receipt.result IN ('date_queued', 'date_unavailable'))
                  OR (kind = 'date' AND receipt.result IN ('date_ended', 'date_unconfirmed')
                      AND %s AND (receipt.result = 'date_unconfirmed' OR %s)))
           RETURNING status, sim_id""",
        (request.result, visit_failure, date_failure, request.reason, request.branch_id, request.actor_sim_id, request.operation_id,
         request.game_queued, request.started),
    )
    row = await cursor.fetchone()
    if row and request.game_queued:
        await conn.execute("""
            UPDATE phase0_turn
            SET response = response || jsonb_build_object(
                'meeting_events', coalesce(response->'meeting_events', '{}'::jsonb) || %s::jsonb)
            WHERE operation_id = %s AND request->>'structured' = 'true'
            """, (Jsonb({"game_queued": True, **({"started": True} if request.started else {})}), request.operation_id))
    if row and row[0] == "fulfilled" and visit_sms:
        await deliver_visit_sms(conn, request, row[1])
    if row is None and request.confirm:
        cursor = await conn.execute(
            """SELECT status FROM townwhisper_promise WHERE branch_id = %s AND actor_sim_id = %s AND operation_id = %s
               AND receipt_result = %s AND receipt_reason IS NOT DISTINCT FROM %s""",
            (request.branch_id, request.actor_sim_id, request.operation_id, request.result, request.reason),
        )
        row = await cursor.fetchone()
    return row[0] if row else None


async def deliver_visit_sms(conn, request, recipient):
    await conn.execute(f"""
        WITH activity AS ({PHONE_ACTIVITY}), previous AS (
            SELECT operation_id, position FROM activity WHERE contact = %(recipient)s
              AND (operation_id, position) <> (%(operation)s, 2)
            ORDER BY sent_at DESC, operation_id DESC, position DESC LIMIT 1
        ), recent_sms AS (
            SELECT visit_sms_at FROM townwhisper_promise
            WHERE branch_id = %(branch)s AND actor_sim_id = %(actor)s
              AND visit_sms_at > now() - interval '1 hour'
        )
        UPDATE townwhisper_promise SET message = 'Я уже на участке. Спасибо за приглашение!',
            visit_sms_at = clock_timestamp()
        WHERE operation_id = %(operation)s
          AND EXISTS (SELECT 1 FROM phase0_turn WHERE operation_id = %(operation)s
                      AND request->>'channel' = 'phone'
                      AND (request->>'friendship')::double precision >= 35)
          AND NOT EXISTS (
              SELECT 1 FROM previous
              LEFT JOIN townwhisper_phone_seen seen ON seen.branch_id = %(branch)s
                  AND seen.actor_sim_id = %(actor)s AND seen.sim_id = %(recipient)s
              WHERE (seen.operation_id, seen.position) IS DISTINCT FROM (previous.operation_id, previous.position)
          )
          AND (SELECT count(*) FROM recent_sms) < %(limit)s
          AND NOT EXISTS (SELECT 1 FROM recent_sms WHERE visit_sms_at > now() - interval '2 minutes')
    """, {"branch": request.branch_id, "branch_text": str(request.branch_id), "actor": request.actor_sim_id,
          "recipient": recipient, "operation": request.operation_id, "limit": request.visit_sms_limit})
