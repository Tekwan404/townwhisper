from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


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
    result: Literal["message_shown", "visit_unavailable", "sim_unavailable", "arrived", "date_unavailable", "date_queued"]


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
    # A lost claim or a large game-time jump is recorded without replaying the notification.
    await conn.execute(
        """UPDATE townwhisper_promise SET status = 'unfulfilled'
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
           ) RETURNING operation_id, sim_id, kind, subject, message, place""",
        (now, branch, actor, now, request.include_dates, request.invitations, request.legacy),
    )
    row = await cursor.fetchone()
    return dict(zip(("operation_id", "sim_id", "kind", "subject", "message", "place"), row)) if row else None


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
            RETURNING operation_id, place
        """, (minute, *params))
    else:
        cursor = await conn.execute(selector, params)
    row = await cursor.fetchone()
    if claim:
        return {"operation_id": row[0], "place": row[1]} if row else None
    return row is not None


async def record_receipt(conn, request):
    cursor = await conn.execute(
        """WITH receipt(result) AS (VALUES (%s::text))
           UPDATE townwhisper_promise
           SET status = CASE WHEN (kind = 'phone_message' AND receipt.result = 'message_shown')
                                   OR (place IS NOT NULL AND kind = 'visit' AND receipt.result = 'arrived')
                             THEN 'fulfilled'
                             WHEN kind = 'date' AND receipt.result = 'date_queued' THEN 'handed_off'
                             ELSE 'unfulfilled' END,
               message = CASE WHEN kind = 'visit' AND receipt.result = 'arrived'
                              THEN 'Уже на участке. Увидимся!'
                              WHEN kind = 'date' AND receipt.result = 'date_queued'
                              THEN 'Давай выберем место в окне игры.' ELSE message END,
               delivered_at = CASE WHEN (kind = 'phone_message' AND receipt.result = 'message_shown')
                                     OR (kind = 'visit' AND receipt.result IN ('arrived', 'visit_unavailable'))
                                     OR (kind = 'date' AND receipt.result IN ('date_queued', 'date_unavailable'))
                                   THEN clock_timestamp() END
           FROM receipt
           WHERE branch_id = %s AND actor_sim_id = %s AND operation_id = %s AND status = 'claimed'
             AND (receipt.result = 'sim_unavailable'
                  OR (kind = 'phone_message' AND receipt.result = 'message_shown')
                  OR (kind = 'visit' AND (receipt.result = 'visit_unavailable' OR
                                          (place IS NOT NULL AND receipt.result = 'arrived')))
                  OR (kind = 'date' AND receipt.result IN ('date_queued', 'date_unavailable')))
           RETURNING status""",
        (request.result, request.branch_id, request.actor_sim_id, request.operation_id),
    )
    row = await cursor.fetchone()
    return row[0] if row else None
