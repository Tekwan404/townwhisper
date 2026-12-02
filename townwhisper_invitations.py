from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from psycopg.types.json import Jsonb
from pydantic import ConfigDict, Field, model_validator

from townwhisper_memory import lock_pair
from townwhisper_promises import PromiseScope


class InvitationRequest(PromiseScope):
    model_config = ConfigDict(extra="forbid")
    game_minute: int = Field(strict=True, ge=0, le=1_000_000_000)
    operation_id: UUID
    sim_id: str = Field(pattern=r"^[0-9]{1,20}$")
    kind: Literal["visit", "date"]
    when: Literal["now", "later"]
    delay_minutes: int | None = Field(default=None, strict=True, ge=0, le=1440)
    message: str | None = Field(default=None, min_length=1, max_length=500)
    channel: Literal["phone", "live"] | None = None
    place: Literal["home", "current_lot"]
    eligible: bool = Field(strict=True)
    adults: bool = Field(strict=True)
    busy: bool = Field(strict=True)
    friendship: float = Field(ge=-10000, le=10000, allow_inf_nan=False)
    romance: float = Field(ge=-10000, le=10000, allow_inf_nan=False)
    mood: Literal["comfortable", "uncomfortable", "other"]
    initiated_by: Literal["player", "sim"] = "player"

    @model_validator(mode="after")
    def check_pair_and_place(self):
        if self.actor_sim_id == self.sim_id or (self.kind == "visit" and self.place != "home"):
            raise ValueError("Invalid invitation participants or place")
        if self.delay_minutes is not None and (self.delay_minutes > 0) != (self.when == "later"):
            raise ValueError("Invalid invitation delay")
        return self

    @property
    def delay(self):
        if self.delay_minutes is not None:
            return self.delay_minutes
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


def decide(request):
    if not request.eligible or (request.kind == "date" and not request.adults):
        return False, "Так не получится. Может, просто поговорим?"
    if request.busy and request.when == "now":
        return False, "Сейчас не могу вырваться. Давай как-нибудь позже?"
    if request.mood == "uncomfortable":
        return False, "Спасибо, что позвали. Мне сейчас хочется немного побыть в одиночестве."
    if request.friendship < (10 if request.mood == "comfortable" else 20):
        return False, "Давай сначала познакомимся получше."
    if request.kind == "date" and request.romance < 15:
        return False, "Мне нравится с тобой общаться, но я пока не готов к свиданию."
    if request.when == "later":
        return True, f"Договорились. Увидимся через {format_delay(request.delay)}!"
    if request.mood == "comfortable":
        return True, "С удовольствием! Скоро увидимся."
    return True, "Хорошо, договорились. Скоро увидимся."


async def store_invitation(conn, request):
    payload = request.model_dump(mode="json", exclude_none=True)
    await lock_pair(conn, request.branch_id, request.actor_sim_id, request.sim_id)
    await conn.execute("SELECT pg_advisory_lock(%s)", (int.from_bytes(request.operation_id.bytes[:8], "big", signed=True),))
    async with conn.transaction():
        cursor = await conn.execute("SELECT request, response FROM phase0_turn WHERE operation_id = %s",
                                    (request.operation_id,))
        prior = await cursor.fetchone()
        if prior:
            stored = prior[0]
            if any(stored.get(key) != value for key, value in payload.items()):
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

        accepted, reply = decide(request)
        due = request.game_minute + request.delay
        subject = "Свидание" if request.kind == "date" else "В гости"
        place = "дома" if request.place == "home" else "на текущем участке"
        result = {"accepted": accepted, "reply": reply, "due_minute": due if accepted else None}
        payload["prompt"] = request.message or subject
        if request.initiated_by == "sim":
            payload["autonomous"] = True
        response = {"reply": reply, "importance": 2 if accepted else 1,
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
                 request.place),
            )
        return result
