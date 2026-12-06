from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from psycopg.types.json import Jsonb
from pydantic import ConfigDict, Field, model_validator

from mod.townwhisper_invitation_text import invitation_day_hint, parse_invitation, parse_invitation_with_companions
from mod.townwhisper_slice import adult_pair
from townwhisper_memory import lock_pair
from townwhisper_promises import PromiseScope


class InvitationRequest(PromiseScope):
    model_config = ConfigDict(extra="forbid")
    game_minute: int = Field(strict=True, ge=0, le=1_000_000_000)
    operation_id: UUID
    sim_id: str = Field(pattern=r"^[0-9]{1,20}$")
    kind: Literal["visit", "date"]
    when: Literal["now", "later", "unspecified"]
    delay_minutes: int | None = Field(default=None, strict=True, ge=0, le=10080)
    message: str | None = Field(default=None, min_length=1, max_length=500)
    channel: Literal["phone", "live"] | None = None
    place: Literal["home", "current_lot"]
    eligible: bool = Field(strict=True)
    adults: bool = Field(strict=True)
    actor_age: str | None = Field(default=None, max_length=24)
    recipient_age: str | None = Field(default=None, max_length=24)
    structured: bool = Field(default=False, strict=True)
    busy: bool = Field(strict=True)
    friendship: float = Field(ge=-10000, le=10000, allow_inf_nan=False)
    romance: float = Field(ge=-10000, le=10000, allow_inf_nan=False)
    mood: Literal["comfortable", "uncomfortable", "other"]
    initiated_by: Literal["player", "sim"] = "player"
    companions: list[str] | None = Field(default=None, max_length=3)

    @model_validator(mode="after")
    def check_pair_and_place(self):
        if self.actor_sim_id == self.sim_id or (self.kind == "visit" and self.place != "home"):
            raise ValueError("Invalid invitation participants or place")
        if self.delay_minutes is not None and (self.when == "unspecified" or
                                                (self.delay_minutes > 0) != (self.when == "later")):
            raise ValueError("Invalid invitation delay")
        if self.companions and self.kind != "visit":
            raise ValueError("Companions are only supported for visits")
        return self

    @property
    def age_eligible(self):
        return self.adults and adult_pair(self.actor_age, self.recipient_age)

    @property
    def resolved_companions(self):
        if self.companions:
            return list(self.companions)[:3]
        if self.kind == "visit" and self.message:
            return parse_invitation_with_companions(
                self.message, self.kind, self.game_minute, default_day="сегодня" if self.structured else None
            )[2]
        return []

    @property
    def delay(self):
        if self.delay_minutes is not None:
            return self.delay_minutes
        if self.when == "unspecified":
            return parse_invitation(self.message or "", self.kind, self.game_minute,
                                    default_day="сегодня" if self.structured else None)[1]
        return 60 if self.when == "later" else 0


def format_delay(minutes):
    if minutes == 60:
        return "час"
    if minutes % 60:
        return f"{minutes} мин"
    hours = minutes // 60
    ending = "часов"
    if not 11 <= hours % 100 <= 14:
        if hours % 10 == 1:
            ending = "час"
        elif 2 <= hours % 10 <= 4:
            ending = "часа"
    return f"{hours} {ending}"


def decide(request, delay):
    if request.kind == "date" and not request.age_eligible:
        return False, "На свидание могут пойти только молодые взрослые и старше.", None
    if not request.eligible:
        return False, "Этот сим сейчас недоступен для встречи.", None
    if delay is None:
        return False, "На какое время договоримся?", None
    if request.mood == "uncomfortable":
        return False, "Спасибо, что позвали. Мне сейчас хочется немного побыть в одиночестве.", None
    if request.friendship < (10 if request.mood == "comfortable" else 20):
        return False, "Давай сначала познакомимся получше.", None
    if request.kind == "date" and request.romance < 15:
        return False, "Мне нравится с тобой общаться, но я пока не готов к свиданию.", None
    if request.busy and delay == 0 and request.structured:
        tomorrow = (request.game_minute // 1440 + 1) * 1440 + 18 * 60
        return False, "Сегодня я занят. Как насчёт завтра в 18:00?", tomorrow
    if request.busy and delay == 0:
        return False, "Сейчас я на работе. Давай попробуем через два часа?", request.game_minute + 120
    if delay > 0:
        if delay <= 1440:
            return True, f"Договорились. Увидимся через {format_delay(delay)}!", None
        return True, "Договорились, увидимся в назначенное время!", None
    if request.mood == "comfortable":
        return True, "С удовольствием! Скоро увидимся.", None
    return True, "Хорошо, договорились. Скоро увидимся.", None


async def store_invitation(conn, request, planner=None):
    payload = request.model_dump(mode="json", exclude_none=True)
    await lock_pair(conn, request.branch_id, request.actor_sim_id, request.sim_id)
    await conn.execute("SELECT pg_advisory_lock(%s)", (int.from_bytes(request.operation_id.bytes[:8], "big", signed=True),))
    cursor = await conn.execute("SELECT request, response FROM phase0_turn WHERE operation_id = %s",
                                (request.operation_id,))
    prior = await cursor.fetchone()
    if prior:
        stored = prior[0]
        if any(stored.get(key, False if key == "structured" else None) != value for key, value in payload.items()):
            raise HTTPException(status_code=409, detail="Operation ID already used")
        return prior[1]["invitation"]
    cursor = await conn.execute("SELECT 1 FROM townwhisper_forgotten_operation WHERE operation_id = %s",
                                (request.operation_id,))
    if await cursor.fetchone():
        raise HTTPException(status_code=409, detail="Operation was erased")
    cursor = await conn.execute("SELECT 1 FROM townwhisper_turn_job WHERE operation_id = %s",
                                (request.operation_id,))
    if await cursor.fetchone():
        raise HTTPException(status_code=409, detail="Operation ID already used")

    delay = request.delay
    place_key = request.place
    source = "text"
    if (planner is not None and request.message and request.eligible and not request.structured
            and adult_pair(request.actor_age, request.recipient_age)):
        plan = await planner(request)
        if plan is not None:
            delay, place_key = plan
            source = "model"
    async with conn.transaction():
        accepted, reply, offer = decide(request, delay)
        if request.structured and (accepted or offer):
            cursor = await conn.execute("""
                SELECT 1 FROM townwhisper_promise
                WHERE branch_id = %s AND actor_sim_id = %s AND sim_id = %s
                  AND status IN ('pending', 'claimed') LIMIT 1
                """, (request.branch_id, request.actor_sim_id, request.sim_id))
            if await cursor.fetchone():
                accepted, reply, offer = False, "У нас уже есть план. Давай сначала разберёмся с ним.", None
        due = request.game_minute + delay if accepted else None
        subject = "Свидание" if request.kind == "date" else "В гости"
        companions = request.resolved_companions
        if companions:
            payload["companions"] = companions
        place = ("дома" if place_key == "home" else "место выберем в игре" if request.structured
                 else "на текущем участке")
        result = {"accepted": accepted, "reply": reply, "due_minute": due, "plan_source": source}
        if companions:
            result["companions"] = companions
        if not accepted:
            if request.kind == "date" and not request.age_eligible:
                result["system_reason"] = "На свидание могут пойти только молодые взрослые и старше."
            elif not request.eligible:
                result["system_reason"] = "Этот сим сейчас недоступен для встречи."
        if request.structured:
            if accepted:
                result["decision"] = "accepted"
            elif offer:
                result["decision"] = "countered"
            elif delay is None and request.eligible and (request.kind == "visit" or request.age_eligible):
                result["decision"] = "needs_time"
            else:
                result["decision"] = "declined"
        if due is not None or offer is not None:
            days = ("воскресенье", "понедельник", "вторник", "среда", "четверг", "пятница", "суббота")
            day, minutes = divmod(due if due is not None else offer, 1440)
            today = request.game_minute // 1440
            day_label = "сегодня" if day == today else "завтра" if day == today + 1 else days[day % 7]
            label = "Договорились" if due is not None else "Предложено"
            comp_note = f" (+{', '.join(companions)})" if companions else ""
            result["summary"] = f"{label}: {day_label}, {minutes // 60:02d}:{minutes % 60:02d} · {place}{comp_note}"
            if offer is not None:
                result["offered_minute"] = offer
        payload["prompt"] = request.message or subject
        if request.initiated_by == "sim":
            payload["autonomous"] = True
        history_reply = reply
        if request.channel == "phone" and "summary" in result and not result.get("system_reason"):
            history_reply += "\n" + result["summary"]
        if request.kind == "date" and due is not None:
            result["ui_hint"] = "В назначенный час откройте переписку и нажмите «Выбрать место»."
        response = {"reply": history_reply, "importance": 2 if accepted else 1,
                    "memory": subject + " " + place + (" · договорились" if accepted else " · отказ"),
                    "invitation": result}
        await conn.execute("INSERT INTO phase0_turn (operation_id, request, response) VALUES (%s, %s, %s)",
                           (request.operation_id, Jsonb(payload), Jsonb(response)))
        if accepted:
            await conn.execute(
                """INSERT INTO townwhisper_promise
                   (operation_id, branch_id, actor_sim_id, sim_id, kind, subject, due_minute, message, place)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                (request.operation_id, request.branch_id, request.actor_sim_id, request.sim_id,
                 request.kind, response["memory"], due, "Извини, не получится встретиться. Давай перенесём?",
                 place_key),
            )
        return result


class MeetingCommand(PromiseScope):
    sim_id: str = Field(pattern=r"^[0-9]{1,20}$")
    operation_id: UUID
    action: Literal["accept", "cancel", "game_queued", "started"]
    game_minute: int = Field(strict=True, ge=0, le=1_000_000_000)
    actor_age: str | None = Field(default=None, max_length=24)
    recipient_age: str | None = Field(default=None, max_length=24)


async def latest_meeting(conn, branch, actor, recipient):
    cursor = await conn.execute("""
        SELECT t.operation_id, t.request, t.response->'invitation', t.response->'meeting_events',
               p.status, p.message, p.due_minute, p.receipt_result
        FROM phase0_turn t LEFT JOIN townwhisper_promise p USING (operation_id)
        WHERE t.request->>'branch_id' = %s AND t.request->>'actor_sim_id' = %s AND t.request->>'sim_id' = %s
          AND t.request->>'structured' = 'true'
        ORDER BY (p.status IN ('pending', 'claimed') OR
                  (p.status IS NULL AND t.response->'invitation'->>'decision' = 'countered'
                   AND NOT (coalesce(t.response->'meeting_events', '{}'::jsonb) ? 'cancel'))) DESC NULLS LAST,
                 t.created_at DESC, t.operation_id DESC LIMIT 1
        """, (str(branch), actor, recipient))
    row = await cursor.fetchone()
    if row is None:
        return None
    operation, request, decision, events, status, message, due, receipt = row
    events = events or {}
    return {"id": operation.hex, "kind": request["kind"], "place": request["place"],
            "decision": decision["decision"], "decision_text": decision["reply"], "summary": decision.get("summary", ""),
            "offered_minute": decision.get("offered_minute"), "due_minute": due,
            "time_hint": invitation_day_hint(request.get("message")) if decision["decision"] == "needs_time" else None,
            "state": "cancelled" if "cancel" in events else status or decision["decision"],
            "queued": "game_queued" in events or status == "handed_off",
            "started": "started" in events or receipt == "arrived",
            "companions": request.get("companions") or [],
            "result": message if status in ("fulfilled", "unfulfilled", "handed_off") else None}


def meeting_followup_reply(meeting):
    if meeting is None:
        return None
    state = meeting["state"]
    if state in ("declined", "needs_time", "countered"):
        return meeting["decision_text"]
    if state == "cancelled":
        return "Мы же отменили встречу."
    if state == "pending":
        hour, minute = divmod(meeting["due_minute"] % 1440, 60)
        return f"Мы договорились на {hour:02d}:{minute:02d}."
    if state in ("claimed", "handed_off"):
        return "Мы уже встретились." if meeting["started"] else "Я помню, о чём мы договорились."
    return meeting.get("result") or "Давай поговорим об этом чуть позже."


async def change_meeting(conn, command):
    if command.action in ("accept", "cancel"):
        await conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s), 31459)",
                           (":".join((str(command.branch_id), *sorted((command.actor_sim_id, command.sim_id)))),))
    cursor = await conn.execute("""
        SELECT request, response FROM phase0_turn
        WHERE operation_id = %s AND request->>'branch_id' = %s AND request->>'actor_sim_id' = %s
          AND request->>'sim_id' = %s AND request->>'structured' = 'true' FOR UPDATE
        """, (command.operation_id, str(command.branch_id), command.actor_sim_id, command.sim_id))
    row = await cursor.fetchone()
    if row is None:
        raise HTTPException(404, "Meeting unavailable")
    request, response = row
    events = response.get("meeting_events", {})
    action = command.action
    if action in events:
        return {"action": action}
    cursor = await conn.execute(
        "SELECT status FROM townwhisper_promise WHERE operation_id = %s FOR UPDATE",
        (command.operation_id,),
    )
    plan = await cursor.fetchone()
    status = plan[0] if plan else None
    offer = response["invitation"].get("offered_minute")
    if action == "accept":
        if (status is not None or not offer or offer < command.game_minute or "cancel" in events
                or (request["kind"] == "date" and not adult_pair(command.actor_age, command.recipient_age))):
            raise HTTPException(409, "Proposal is no longer available")
        cursor = await conn.execute("""
            SELECT 1 FROM townwhisper_promise
            WHERE branch_id = %s AND actor_sim_id = %s AND sim_id = %s AND status IN ('pending', 'claimed')
            """, (command.branch_id, command.actor_sim_id, command.sim_id))
        if await cursor.fetchone():
            raise HTTPException(409, "Meeting already planned")
        await conn.execute("""
            INSERT INTO townwhisper_promise
            (operation_id, branch_id, actor_sim_id, sim_id, kind, subject, due_minute, message, place)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (command.operation_id, command.branch_id, command.actor_sim_id, command.sim_id,
                  request["kind"], "Встреча запланирована", offer,
                  "Встречу придётся перенести.", request["place"]))
    elif action == "cancel":
        if status != "pending" and not (status is None and offer):
            raise HTTPException(409, "Meeting is already in progress or over")
        if status == "pending":
            await conn.execute("""
                UPDATE townwhisper_promise SET status = 'unfulfilled', message = 'План отменён.',
                    delivered_at = clock_timestamp() WHERE operation_id = %s
                """, (command.operation_id,))
    elif status not in ("claimed", "fulfilled", "handed_off") or (action == "started" and "game_queued" not in events):
        raise HTTPException(409, "Meeting transition is no longer available")
    await conn.execute("""
        UPDATE phase0_turn SET response = response || jsonb_build_object('meeting_events', %s::jsonb)
        WHERE operation_id = %s
        """, (Jsonb(dict(events, **{action: command.game_minute})), command.operation_id))
    return {"action": action}
