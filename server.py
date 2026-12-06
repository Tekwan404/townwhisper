# TOWNWHISPER_V3_PATCHED
from typing import Any as _TWAny
import asyncio
import logging
import os
import re
import secrets
import sys
from contextlib import asynccontextmanager
from typing import Annotated, Literal
from uuid import UUID

import psycopg
import uvicorn
from fastapi import FastAPI, Header, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, PrivateAttr
from starlette.middleware.trustedhost import TrustedHostMiddleware

from mod.townwhisper_invitation_text import MEETING_FOLLOWUP, UNCONFIRMED_PHONE_ACTION
from townwhisper_invitations import InvitationRequest, MeetingCommand, change_meeting, latest_meeting, meeting_followup_reply, store_invitation
from townwhisper_memory import erase_pair, lock_pair, memory_terms, read_entries, read_memory, read_phone_thread, read_phone_inbox, mark_phone_thread_seen, read_profile, recall_events, store_action_receipt
from townwhisper_memory import phone_activity_cursor
from townwhisper_local_reply import local_reply
from townwhisper_memory_v2 import apply_runtime_settings, load_runtime_settings, load_sim_profile
from townwhisper_phone_api import install_phone
from townwhisper_promises import PromisePlan, PromisePoll, PromiseReceipt, PromiseScope, DateClaim, claim_due, due_date, record_receipt, store_promise
from townwhisper_provider import (
    PROVIDER_PRESETS, CallBudget, InvalidProviderReply, ProviderBudgetExhausted, ProviderConfig, ProviderError,
    plan_invitation, request_reply, validate_plan, validate_world_command,
)
from mod.townwhisper_slice import adult_pair, dev_enabled
from townwhisper_story import StoryNotes, StoryUpdate, load_story, save_story
from townwhisper_v2_bridge import enrich_turn_input, record_turn_consequences


DSN = os.environ["PHASE0_DSN"]
TOKEN = os.environ["PHASE0_TOKEN"]
PROVIDER = ProviderConfig.from_environment(os.environ)
if len(TOKEN) != 64 or any(ch not in "0123456789abcdef" for ch in TOKEN):
    raise RuntimeError("PHASE0_TOKEN must contain 64 lowercase hexadecimal characters")

DEV = dev_enabled()

RUNTIME_FLAGS: dict[str, _TWAny] = {
    "gossip_enabled": True,
    "reflections_enabled": True,
    "show_thoughts": True,
    "wickedwhims_enabled": False,
    "autonomy_cooldown": 120,
    "autonomy_limit": 4,
    "reply_language": "auto",
}


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        async with await psycopg.AsyncConnection.connect(DSN, connect_timeout=3) as conn:
            saved = await load_runtime_settings(conn)
        apply_runtime_settings(
            saved,
            PROVIDER,
            RUNTIME_FLAGS,
            presets=PROVIDER_PRESETS,
            call_budget_cls=CallBudget,
        )
    except psycopg.Error as error:
        logger.warning("Runtime settings load skipped (%s, SQLSTATE %s)", type(error).__name__, error.sqlstate)
    yield


app = FastAPI(title="Townwhisper", docs_url=None, redoc_url=None, lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
logger = logging.getLogger("uvicorn.error")


GameLabel = Annotated[str, Field(min_length=1, max_length=128)]
SimId = Annotated[str, Field(pattern=r"^[0-9]{1,20}$")]
RelationshipScore = Annotated[float, Field(allow_inf_nan=False, ge=-10000, le=10000)]
MAX_PREVIOUS_TURNS = 4
AUTONOMOUS_CALLS_PER_HOUR = 3
PHONE_INVITATION_REDIRECT = re.compile(
    r"\b(?:через приглашени[ея]|(?:пришли|отправь|оформи|подтверди) (?:[\w-]+ ){0,2}приглашение"
    r"|в карточке приглашения|(?:send|confirm|accept) (?:me )?(?:(?:an?|the) )?invitation)\b",
    re.IGNORECASE,
)



class RelationshipContext(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    friendship: RelationshipScore | None = None
    romance: RelationshipScore | None = None
    bits: list[GameLabel] | None = Field(default=None, max_length=80)


class RomanceContext(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ww_detected: bool | None = None
    attraction: GameLabel | None = None
    steamy_scene_active: bool | None = None
    privacy: GameLabel | None = None


class CharacterContext(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    recipient_name: GameLabel
    actor_name: GameLabel | None = None
    age: GameLabel | None = None
    actor_age: GameLabel | None = None
    mood: GameLabel | None = None
    personality_traits: list[GameLabel] | None = Field(default=None, max_length=32)
    equipped_traits: list[GameLabel] | None = Field(default=None, max_length=128)
    relationship: RelationshipContext | None = None
    mood_reason: GameLabel | None = None
    careers: list[GameLabel] | None = Field(default=None, max_length=4)
    location: GameLabel | None = None
    nearby: list[GameLabel] | None = Field(default=None, max_length=6)
    game_time: GameLabel | None = None
    actor_mood: GameLabel | None = None
    day_of_week: GameLabel | None = None
    weather: GameLabel | None = None
    current_activity: GameLabel | None = None
    lot_traits: list[GameLabel] | None = Field(default=None, max_length=5)
    active_buffs: list[GameLabel] | None = Field(default=None, max_length=4)
    romance_context: RomanceContext | None = None
    needs: dict[Literal["hunger", "energy", "bladder", "fun", "social", "hygiene"], RelationshipScore] | None = None


class TurnRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    schema_version: Literal[1]
    operation_id: UUID
    sim_id: SimId
    actor_sim_id: SimId | None = None
    branch_id: UUID | None = None
    previous_operation_id: UUID | None = None
    prompt: str = Field(min_length=1, max_length=500)
    speech_style: Literal["normal", "whisper", "shout", "thought"] | None = None
    scene_id: UUID | None = None
    autonomous: Literal[True] | None = None
    autonomy_limit: int | None = Field(default=None, strict=True, ge=0, le=12)
    game_context: CharacterContext | None = None
    use_story: Literal[True] | None = None
    reply_language: Literal["ru", "en"] | None = None
    channel: Literal["phone"] | None = None
    phone_relationships: Literal[True] | None = None
    allow_plans: Literal[True] | None = None
    game_minute: int | None = Field(default=None, strict=True, ge=0, le=1_000_000_000)

    @property
    def plans_allowed(self):
        return bool(self.allow_plans and self.branch_id and self.actor_sim_id
                    and self.actor_sim_id != self.sim_id and self.game_minute is not None
                    and not self.autonomous
                    and self.speech_style not in ("thought", "whisper"))


class ModelReply(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    reply: str = Field(min_length=1, max_length=400)


class TurnResponse(ModelReply):
    _consequences: dict[str, _TWAny] = PrivateAttr(default_factory=dict)
    thought: str | None = None
    emotion_intensity: int | None = Field(default=None, ge=1, le=3)
    mood_reason_hint: str | None = None
    world_command: dict[str, _TWAny] | None = None
    schema_version: Literal[1] = 1
    operation_id: UUID
    source: Literal["fixture", "model", "age_policy", "meeting"]
    emotion: Literal[
        "joy", "sadness", "anger", "flirt", "embarrassment", "fear", "boredom", "surprise",
        "tense", "confident", "playful", "energized", "neutral",
    ] | None = None
    action: Literal["none", "hug", "high_five"] | None = None
    memory: str | None = Field(default=None, max_length=360)
    importance: int | None = Field(default=None, ge=0, le=5)
    friendship_delta: int | None = Field(default=None, ge=-5, le=5, strict=True)
    romance_delta: int | None = Field(default=None, ge=-5, le=5, strict=True)
    plan: PromisePlan | None = None


class SceneRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    turns: list[TurnRequest] = Field(min_length=2, max_length=3)


class SceneResponse(BaseModel):
    replies: list[TurnResponse]


class MemoryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    branch_id: UUID
    actor_sim_id: SimId
    sim_id: SimId
    query: str = Field(default="", max_length=80)


class RememberedTurn(BaseModel):
    player_message: str
    recipient_reply: str


class MemoryResponse(BaseModel):
    profile: CharacterContext | None
    turns: list[RememberedTurn]


class EraseRequest(MemoryRequest):
    mode: Literal["last", "pair", "entry"]
    operation_id: UUID | None = None


class EntryRequest(MemoryRequest):
    view: Literal["all", "moments"] = "all"
    offset: int = Field(default=0, ge=0, le=6000)


class MemoryEntry(RememberedTurn):
    operation_id: UUID
    occurred_at: str
    memory: str | None
    actor_sim_id: SimId
    channel: Literal["in_person", "phone"]
    autonomous: bool
    promise_status: Literal["pending", "claimed", "fulfilled", "unfulfilled", "handed_off"] | None
    promise_subject: str | None
    promise_kind: Literal["visit", "date", "phone_message"] | None = None
    action: Literal[
        "hug", "high_five", "sit_together", "visit_with_group", "grab_drink_together",
        "watch_tv_together", "dance_together", "eat_together", "walk_to_object", "leave_lot",
    ] | None = None
    action_outcome: Literal["queued", "started", "rejected", "fulfilled", "unfulfilled"] | None = None


class ActionReceipt(PromiseScope):
    operation_id: UUID
    sim_id: SimId
    action: Literal[
        "hug", "high_five", "sit_together", "visit_with_group", "grab_drink_together",
        "watch_tv_together", "dance_together", "eat_together", "walk_to_object", "leave_lot",
    ]
    outcome: Literal["queued", "started", "rejected", "fulfilled", "unfulfilled"]
    reason: str | None = Field(default=None, max_length=64)


class PhoneRelationshipEffect(BaseModel):
    friendship_delta: int = Field(strict=True, ge=-5, le=5)
    romance_delta: int = Field(strict=True, ge=-5, le=5)


class PhoneLine(BaseModel):
    outgoing: bool
    body: str
    sent_at: str | None = None
    status: Literal["read", "delivered"] | None = None
    operation_id: UUID | None = None
    relationship_effect: PhoneRelationshipEffect | None = None
    card: str | None = None


class PhoneInboxRequest(PromiseScope):
    messenger: bool = False


class PhoneThreadRequest(MemoryRequest):
    messenger: bool = False
    mark_seen: bool = True
    display_receipt: bool = False
    include_operations: bool = False
    game_minute: int | None = Field(default=None, strict=True, ge=0, le=1_000_000_000)


class PhoneThread(BaseModel):
    messages: list[PhoneLine]
    date_ready: bool | None = None
    seen_cursor: str | None = None
    meeting: dict | None = None


class PhoneSeen(MemoryRequest):
    seen_cursor: str = Field(pattern=r"^[0-9a-f]{32}\.[12]$")


class EntriesResponse(BaseModel):
    entries: list[MemoryEntry]
    has_more: bool


def require_local_token(authorization: str) -> None:
    if not secrets.compare_digest(authorization.encode(), ("Bearer " + TOKEN).encode()):
        raise HTTPException(status_code=401, detail="Authentication required")


@app.get("/health")
async def health():
    return {
        "status": "ok", "source": "model" if PROVIDER else ("fixture" if DEV else "offline"),
        "model": PROVIDER.model if PROVIDER else None,
        "calls_remaining": PROVIDER.budget.remaining if PROVIDER else None,
        "fixture_enabled": DEV,
    }


@app.post("/v1/invitations")
async def create_invitation(request: InvitationRequest, authorization: str = Header(default="")):
    require_local_token(authorization)
    try:
        async with await psycopg.AsyncConnection.connect(DSN, connect_timeout=3, autocommit=True) as conn:
            await conn.execute("SET lock_timeout = '4s'")
            planner = (lambda invitation: plan_invitation(PROVIDER, invitation)) if PROVIDER else None
            return await store_invitation(conn, request, planner)
    except psycopg.Error as error:
        logger.warning("Invitation storage failed (%s, SQLSTATE %s)", type(error).__name__, error.sqlstate)
        raise HTTPException(status_code=503, detail="Invitation storage unavailable") from None


@app.post("/v1/invitations/transition")
async def transition_meeting(request: MeetingCommand, authorization: str = Header(default="")):
    require_local_token(authorization)
    try:
        async with await psycopg.AsyncConnection.connect(DSN, connect_timeout=3) as conn:
            return await change_meeting(conn, request)
    except psycopg.Error as error:
        logger.warning("Meeting transition failed (%s, SQLSTATE %s)", type(error).__name__, error.sqlstate)
        raise HTTPException(503, "Meeting storage unavailable") from None


@app.post("/v1/promises/due")
async def due_promises(request: PromisePoll, authorization: str = Header(default="")):
    require_local_token(authorization)
    try:
        async with await psycopg.AsyncConnection.connect(DSN, connect_timeout=3) as conn:
            return {"promise": await claim_due(conn, request)}
    except psycopg.Error as error:
        logger.warning("Promise poll failed (%s, SQLSTATE %s)", type(error).__name__, error.sqlstate)
        raise HTTPException(status_code=503, detail="Promise storage unavailable") from None


@app.post("/v1/promises/receipt")
async def complete_promise(request: PromiseReceipt, authorization: str = Header(default="")):
    require_local_token(authorization)
    try:
        async with await psycopg.AsyncConnection.connect(DSN, connect_timeout=3) as conn:
            return {"status": await record_receipt(conn, request)}
    except psycopg.Error as error:
        logger.warning("Promise receipt failed (%s, SQLSTATE %s)", type(error).__name__, error.sqlstate)
        raise HTTPException(status_code=503, detail="Promise storage unavailable") from None


@app.post("/v1/story", response_model=StoryNotes)
async def edit_story(request: StoryUpdate, authorization: str = Header(default="")):
    require_local_token(authorization)
    if (request.mode == "write") != (request.notes is not None):
        raise HTTPException(status_code=422, detail="Invalid story operation")
    try:
        async with await psycopg.AsyncConnection.connect(DSN, connect_timeout=3) as conn:
            if request.notes is not None:
                await save_story(conn, request)
            return await load_story(conn, request.branch_id, request.sim_id)
    except psycopg.Error as error:
        logger.warning("Story storage failed (%s, SQLSTATE %s)", type(error).__name__, error.sqlstate)
        raise HTTPException(status_code=503, detail="Story storage unavailable") from None


@app.post("/v1/memory", response_model=MemoryResponse)
async def get_memory(request: MemoryRequest, authorization: str = Header(default="")) -> MemoryResponse:
    require_local_token(authorization)
    scope = request.branch_id, request.actor_sim_id, request.sim_id
    try:
        async with await psycopg.AsyncConnection.connect(DSN, connect_timeout=3) as conn:
            profile = await read_profile(conn, *scope)
            turns = await read_memory(conn, *scope, [request.query] if request.query else [], 6)
        return MemoryResponse(profile=profile, turns=turns)
    except psycopg.Error as error:
        logger.warning("Memory storage failed (%s, SQLSTATE %s)", type(error).__name__, error.sqlstate)
        raise HTTPException(status_code=503, detail="Dialogue storage unavailable") from None


@app.post("/v1/phone/thread", response_model=PhoneThread, response_model_exclude_none=True)
async def phone_thread(request: PhoneThreadRequest, authorization: str = Header(default="")):
    require_local_token(authorization)
    try:
        async with await psycopg.AsyncConnection.connect(DSN, connect_timeout=3) as conn:
            scope = (request.branch_id, request.actor_sim_id, request.sim_id)
            await conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            messages = await read_phone_thread(conn, *scope, details=request.messenger,
                                               include_operations=request.include_operations)
            if request.mark_seen and not request.display_receipt:
                await mark_phone_thread_seen(conn, *scope)
            seen_cursor = await phone_activity_cursor(conn, *scope) if request.display_receipt else None
            ready = await due_date(conn, *scope, request.game_minute) if request.game_minute is not None else None
            meeting = await latest_meeting(conn, *scope) if request.messenger else None
            return PhoneThread(messages=messages, date_ready=ready, seen_cursor=seen_cursor, meeting=meeting)
    except psycopg.Error as error:
        logger.warning("Phone thread failed (%s, SQLSTATE %s)", type(error).__name__, error.sqlstate)
        raise HTTPException(status_code=503, detail="Phone storage unavailable") from None


@app.post("/v1/phone/seen")
async def phone_seen(request: PhoneSeen, authorization: str = Header(default="")):
    require_local_token(authorization)
    try:
        async with await psycopg.AsyncConnection.connect(DSN, connect_timeout=3) as conn:
            scope = f"{request.branch_id}:{request.actor_sim_id}:{request.sim_id}"
            await conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s), 31461)", (scope,))
            await mark_phone_thread_seen(conn, request.branch_id, request.actor_sim_id, request.sim_id,
                                         expected=request.seen_cursor)
        return {"ok": True}
    except psycopg.Error as error:
        logger.warning("Phone read receipt failed (%s, SQLSTATE %s)", type(error).__name__, error.sqlstate)
        raise HTTPException(status_code=503, detail="Phone storage unavailable") from None


@app.post("/v1/promises/date/claim")
async def claim_date(request: DateClaim, authorization: str = Header(default="")):
    require_local_token(authorization)
    try:
        async with await psycopg.AsyncConnection.connect(DSN, connect_timeout=3) as conn:
            return {"date": await due_date(conn, request.branch_id, request.actor_sim_id,
                                           request.sim_id, request.game_minute, claim=True)}
    except psycopg.Error as error:
        logger.warning("Date claim failed (%s, SQLSTATE %s)", type(error).__name__, error.sqlstate)
        raise HTTPException(status_code=503, detail="Phone storage unavailable") from None


@app.post("/v1/phone/inbox")
async def phone_inbox(request: PhoneInboxRequest, authorization: str = Header(default="")):
    require_local_token(authorization)
    try:
        async with await psycopg.AsyncConnection.connect(DSN, connect_timeout=3) as conn:
            return {
                "threads": await read_phone_inbox(conn, request.branch_id, request.actor_sim_id, details=request.messenger),
                "can_replace_stock": PROVIDER is not None and PROVIDER.budget.remaining > 0,
            }
    except psycopg.Error as error:
        logger.warning("Phone inbox failed (%s, SQLSTATE %s)", type(error).__name__, error.sqlstate)
        raise HTTPException(status_code=503, detail="Phone storage unavailable") from None


@app.post("/v1/memory/entries", response_model=EntriesResponse)
async def list_memory(request: EntryRequest, authorization: str = Header(default="")):
    require_local_token(authorization)
    try:
        async with await psycopg.AsyncConnection.connect(DSN, connect_timeout=3) as conn:
            rows = await read_entries(conn, request.branch_id, request.actor_sim_id, request.sim_id,
                                      request.query, request.offset, moments=request.view == "moments")
        return EntriesResponse(entries=rows[:6], has_more=len(rows) > 6 and request.offset < 6000)
    except psycopg.Error as error:
        logger.warning("Memory listing failed (%s, SQLSTATE %s)", type(error).__name__, error.sqlstate)
        raise HTTPException(status_code=503, detail="Dialogue storage unavailable") from None


@app.post("/v1/memory/erase")
async def forget_memory(request: EraseRequest, authorization: str = Header(default="")):
    require_local_token(authorization)
    if (request.mode == "entry") != (request.operation_id is not None):
        raise HTTPException(status_code=422, detail="Invalid memory erase operation")
    try:
        async with await psycopg.AsyncConnection.connect(DSN, connect_timeout=3, autocommit=True) as conn:
            await conn.execute("SET lock_timeout = '4s'")
            await lock_pair(conn, request.branch_id, request.actor_sim_id, request.sim_id)
            return {"erased": await erase_pair(conn, request.branch_id, request.actor_sim_id, request.sim_id,
                                               request.mode, request.operation_id)}
    except psycopg.Error as error:
        logger.warning("Memory erase failed (%s, SQLSTATE %s)", type(error).__name__, error.sqlstate)
        raise HTTPException(status_code=503, detail="Dialogue storage unavailable") from None


async def load_previous_turns(conn: psycopg.AsyncConnection, request: TurnRequest) -> list[dict[str, str]]:
    previous_id = request.previous_operation_id
    turns = []
    seen = {request.operation_id}
    if previous_id is None and request.scene_id and request.actor_sim_id and request.branch_id:
        latest = await read_memory(conn, request.branch_id, request.actor_sim_id, request.sim_id, [], MAX_PREVIOUS_TURNS)
        return list(reversed(latest))
    for _ in range(MAX_PREVIOUS_TURNS):
        if previous_id is None:
            break
        if request.actor_sim_id is None or previous_id in seen:
            raise HTTPException(status_code=409, detail="Invalid dialogue continuation")
        seen.add(previous_id)
        cursor = await conn.execute(
            """SELECT request->>'prompt', response->>'reply', request->>'previous_operation_id'
               FROM phase0_turn WHERE operation_id = %s
               AND request->>'actor_sim_id' = %s AND request->>'sim_id' = %s
               AND (request->>'branch_id') IS NOT DISTINCT FROM %s""",
            (previous_id, request.actor_sim_id, request.sim_id,
             str(request.branch_id) if request.branch_id else None),
        )
        row = await cursor.fetchone()
        if row is None:
            if turns:
                # Deleting an older exchange truncates the surviving continuation.
                break
            raise HTTPException(status_code=409, detail="Invalid dialogue continuation")
        player_message, recipient_reply, parent = row
        turns.append({"player_message": player_message, "recipient_reply": recipient_reply})
        previous_id = UUID(parent) if parent else None
    turns.reverse()
    return turns


def fixture_reply(request, previous_turns, memories):
    relationship = request.game_context.relationship if request.game_context else None
    friendship = relationship.friendship if relationship and relationship.friendship is not None else 0
    descriptor = request.game_context.mood or "" if request.game_context else ""
    emotion = {"happy": "joy", "sad": "sadness", "angry": "anger", "tense": "fear",
               "flirty": "flirt", "bored": "boredom", "embarrassed": "embarrassment"}.get(
                   descriptor.casefold(), "neutral")
    phrase = request.prompt.casefold()
    memory = request.prompt[:360] if any(word in phrase for word in ("обещаю", "договорились", "i promise")) else None
    action = "hug" if any(word in phrase for word in ("обним", "hug")) else (
        "high_five" if any(word in phrase for word in ("дай пять", "high five")) else "none")
    if request.channel == "phone":
        action = "none"
    reply = request.prompt[:400] if request.autonomous else local_reply(request.prompt, friendship, previous_turns)
    if request.scene_id and request.game_context and not memories and not request.autonomous:
        if emotion == "anger":
            reply = "Сейчас я на взводе. Давай поговорим прямо." if any("а" <= c <= "я" for c in phrase) else "I'm on edge. Let's speak plainly."
        elif emotion == "sadness":
            reply = "Мне сейчас непросто. Но я слушаю." if any("а" <= c <= "я" for c in phrase) else "I'm having a rough time, but I'm listening."
    if memories and request.prompt.lower().startswith(("помнишь", "remember")):
        reply = ("Помню: " if request.prompt.lower().startswith("помнишь") else "I remember: ") + (
            memories[0].get("memory") or memories[0]["player_message"]
        )[:360]
        event = memories[0]
        result = {
            ("visit", "arrived"): "Визит состоялся.",
            ("visit", "visit_unavailable"): "Визит не состоялся.",
            ("visit", "unfulfilled"): "Визит не подтверждён.",
            ("phone_message", "message_shown"): "Сообщение было доставлено.",
            ("date", "date_queued"): "Игра приняла приглашение. Итог свидания неизвестен.",
        }.get((event.get("event_kind"), event.get("outcome")))
        if result:
            reply = (reply[:340].rstrip() + " " + result)[:400]
    plan = None
    if request.plans_allowed and memory:
        if any(word in phrase for word in ("напиш", "text you", "message you", "приду", "visit")):
            kind = "visit" if "приду" in phrase or "visit" in phrase else "phone_message"
            plan = PromisePlan(kind=kind, with_role="player", in_minutes=10, subject=memory[:160])
    if plan:
        russian = any("а" <= char <= "я" for char in phrase)
        if plan.kind == "visit":
            reply = "Договорились. Загляну через десять минут." if russian else "I'll stop by in ten minutes."
        else:
            reply = "Договорились. Напишу через десять минут." if russian else "I'll text you in ten minutes."
    response = TurnResponse(
        operation_id=request.operation_id,
        source="fixture",
        reply=reply, emotion=emotion, action=action, memory=memory, importance=2 if memory else 0,
        friendship_delta=1 if action != "none" else 0, romance_delta=0, plan=plan,
    )
    response._consequences = {"memory": memory, "importance": 2 if memory else 0, "emotion": emotion}
    return response


async def generate(
    request: TurnRequest, previous_turns: list[dict[str, str]], memories: list[dict[str, str]] | None = None,
    story: dict[str, str] | None = None, v2_context: dict[str, _TWAny] | None = None,
) -> TurnResponse:
    context = request.game_context
    if not context or not adult_pair(context.actor_age, context.age):
        reply = ("Let's keep it friendly." if request.reply_language == "en"
                 else "Давай просто дружески поболтаем.")
        return TurnResponse(operation_id=request.operation_id, source="age_policy",
                            reply=reply, emotion="neutral", action="none")
    if not PROVIDER:
        if not DEV:
            raise HTTPException(status_code=424, detail="Model not configured")
        return fixture_reply(request, previous_turns, memories)

    model_input = dict(v2_context) if v2_context else {}
    model_input.update({
        "player_message": request.prompt,
        "speech_style": request.speech_style or "normal",
        "autonomous_opening": bool(request.autonomous),
        "channel": request.channel or "in_person",
        "reply_language": request.reply_language,
        "story_data": story,
        "plans_allowed": request.plans_allowed,
        "previous_turns": previous_turns,
        "remembered_dialogue": memories or [],
        "character_context": context.model_dump(mode="json", exclude_none=True) if context else None,
    })
    try:
        turn = await request_reply(PROVIDER, model_input)
        return model_turn(request, turn)
    except (ProviderBudgetExhausted, InvalidProviderReply) as error:
        if not DEV:
            raise HTTPException(status_code=502, detail="Dialogue unavailable") from None
        logger.warning("Using dialogue fixture: %s", error)
        return fixture_reply(request, previous_turns, memories)
    except ProviderError as error:
        logger.warning("Dialogue provider failed: %s", error)
        raise HTTPException(status_code=502, detail="Dialogue provider failed") from None


def model_turn(request, turn):
    plan = validate_plan(turn.get("plan")) if request.plans_allowed else None
    phone = request.channel == "phone"
    scoped_phone = (phone and request.phone_relationships and not request.autonomous
                    and request.branch_id and request.actor_sim_id and request.actor_sim_id != request.sim_id)
    world_cmd = validate_world_command(turn.get("world_command"))
    if phone:
        if world_cmd is not None and world_cmd.get("intent") != "visit_with_group":
            world_cmd = None
    elif request.speech_style in ("thought", "whisper") or request.autonomous:
        world_cmd = None

    has_group_visit = phone and world_cmd is not None and world_cmd.get("intent") == "visit_with_group"
    if phone and not has_group_visit and (
        PHONE_INVITATION_REDIRECT.search(turn["say"]) or
        (plan is None and (turn.get("plan") or UNCONFIRMED_PHONE_ACTION.search(turn["say"])))
    ):
        alternate = turn.get("alternate_say")
        if alternate and not (PHONE_INVITATION_REDIRECT.search(alternate) or UNCONFIRMED_PHONE_ACTION.search(alternate)):
            reply = alternate
        else:
            russian = request.reply_language == "ru" or (request.reply_language is None and
                      re.search(r"[а-яё]", request.prompt, re.IGNORECASE))
            reply = "Погоди, что ты имеешь в виду?" if russian else "Wait, what do you mean?"
        return TurnResponse(operation_id=request.operation_id, source="model", reply=reply,
                            emotion="neutral", action="none", friendship_delta=0, romance_delta=0)
    friendship, romance = turn.get("friendship_delta"), turn.get("romance_delta")
    if phone:
        relationship = request.game_context.relationship if request.game_context else None
        friendship = friendship if scoped_phone else 0
        romance = romance if scoped_phone and relationship and (relationship.romance or 0) > 0 else 0
    raw_action = turn.get("action") or "none"
    mapped_action = {"comfort": "hug", "joke": "high_five"}.get(raw_action, raw_action)
    if mapped_action not in ("none", "hug", "high_five"):
        mapped_action = "none"
    response = TurnResponse(
        operation_id=request.operation_id,
        source="model",
        reply=turn["say"],
        emotion=turn["emotion"],
        action="none" if phone else mapped_action,
        memory=turn["memory"],
        importance=turn["importance"],
        friendship_delta=friendship,
        romance_delta=romance,
        plan=plan,
        thought=turn.get("thought") or None,
        emotion_intensity=turn.get("emotion_intensity"),
        mood_reason_hint=turn.get("mood_reason_hint"),
        world_command=world_cmd,
    )
    response._consequences = {
        key: turn.get(key)
        for key in ("memory", "importance", "thought", "emotion", "emotion_intensity", "memory_tags", "impression_shift", "gossip_seed")
        if turn.get(key) is not None
    }
    return response


async def claim_autonomous_call(conn, operation_id, limit):
    async with conn.transaction():
        await conn.execute("SELECT pg_advisory_xact_lock(31459, 31457)")
        await conn.execute("DELETE FROM townwhisper_autonomy_call WHERE started_at <= now() - interval '1 hour'")
        cursor = await conn.execute(
            """INSERT INTO townwhisper_autonomy_call (operation_id)
               SELECT %s WHERE (SELECT count(*) FROM townwhisper_autonomy_call) < %s
               ON CONFLICT DO NOTHING RETURNING operation_id""",
            (operation_id, limit),
        )
        return await cursor.fetchone() is not None


async def store_turns(requests: list[TurnRequest]) -> list[TurnResponse]:
    known = {}
    pending = []
    try:
        async with await psycopg.AsyncConnection.connect(DSN, connect_timeout=3, autocommit=True) as conn:
            await conn.execute("SELECT set_config('lock_timeout', %s, false)", (
                f"{(PROVIDER.timeout if PROVIDER else 3) + 3}s",
            ))
            pairs = {(turn.branch_id, *sorted((turn.actor_sim_id, turn.sim_id))) for turn in requests
                     if turn.branch_id and turn.actor_sim_id}
            for branch, actor, sim in sorted(pairs):
                await lock_pair(conn, branch, actor, sim)
            for lock in sorted({int.from_bytes(turn.operation_id.bytes[:8], "big", signed=True) for turn in requests}):
                await conn.execute("SELECT pg_advisory_lock(%s)", (lock,))
            async with conn.transaction():
                for request in requests:
                    payload = request.model_dump(mode="json", exclude_none=True)
                    result = await prepare_turn(conn, request, payload)
                    if isinstance(result, TurnResponse):
                        known[request.operation_id] = result
                    else:
                        previous, memories, story, meeting_reply, v2_context = result
                        pending.append((request, payload, previous, memories, story, meeting_reply, v2_context))

            if not pending:
                return [known[turn.operation_id] for turn in requests]
            ids = [row[0].operation_id for row in pending]
            try:
                limit = requests[0].autonomy_limit
                if limit is None:
                    limit = AUTONOMOUS_CALLS_PER_HOUR
                if requests[0].autonomous and not await claim_autonomous_call(conn, ids[0], limit):
                    raise HTTPException(status_code=429, detail="Autonomous dialogue limit reached")
                generated = await generate_pending(pending)
            except HTTPException:
                await conn.execute(
                    "UPDATE townwhisper_turn_job SET status = 'failed', updated_at = clock_timestamp() WHERE operation_id = ANY(%s)",
                    (ids,),
                )
                raise
            async with conn.transaction():
                for (request, payload, _, _, _, _, _), response in zip(pending, generated, strict=True):
                    await conn.execute(
                        "INSERT INTO phase0_turn (operation_id, request, response) VALUES (%s, %s, %s)",
                        (response.operation_id, Jsonb(payload), Jsonb(response.model_dump(mode="json", exclude_none=True))),
                    )
                    if response.plan is not None:
                        await store_promise(conn, request, response)
                    known[response.operation_id] = response
                await conn.execute(
                    "UPDATE townwhisper_turn_job SET status = 'done', updated_at = clock_timestamp() WHERE operation_id = ANY(%s)",
                    (ids,),
                )
        for (request, _, _, _, _, _, _), response in zip(pending, generated, strict=True):
            if request.branch_id and request.actor_sim_id and response.source in ("model", "fixture"):
                turn_result = {
                    "emotion": response.emotion or "neutral",
                    "emotion_intensity": response.emotion_intensity or 1,
                    "thought": response.thought or "",
                    "memory": response.memory,
                    "importance": response.importance or 0,
                    **response._consequences,
                }
                try:
                    async with await psycopg.AsyncConnection.connect(DSN, connect_timeout=3) as v2_conn:
                        await record_turn_consequences(
                            v2_conn,
                            branch_id=request.branch_id,
                            actor_sim_id=request.actor_sim_id,
                            sim_id=request.sim_id,
                            sim_name=(request.game_context.recipient_name if request.game_context else "Sim"),
                            operation_id=response.operation_id,
                            turn_result=turn_result,
                            game_context=(request.game_context.model_dump(mode="json", exclude_none=True) if request.game_context else {}),
                            game_minute=request.game_minute or 0,
                            provider=(PROVIDER if isinstance(PROVIDER, ProviderConfig) else None),
                            reflections_enabled=bool(RUNTIME_FLAGS.get("reflections_enabled", True)),
                            gossip_enabled=bool(RUNTIME_FLAGS.get("gossip_enabled", True)),
                            auto_feed_enabled=isinstance(PROVIDER, ProviderConfig),
                            language=request.reply_language or "ru",
                        )
                        await v2_conn.commit()
                except Exception as error:
                    logger.warning("V2 consequence recording failed: %s", error)
        return [known[turn.operation_id] for turn in requests]
    except psycopg.Error as error:
        logger.warning("Dialogue storage failed (%s, SQLSTATE %s)", type(error).__name__, error.sqlstate)
        raise HTTPException(status_code=503, detail="Dialogue storage unavailable") from None


async def prepare_turn(conn, request, payload):
    cursor = await conn.execute("SELECT request, response FROM phase0_turn WHERE operation_id = %s",
                                (request.operation_id,))
    row = await cursor.fetchone()
    if row is not None:
        if row[0] != payload:
            raise HTTPException(status_code=409, detail="Operation ID already used")
        return TurnResponse.model_validate(row[1])
    cursor = await conn.execute("SELECT 1 FROM townwhisper_forgotten_operation WHERE operation_id = %s",
                                (request.operation_id,))
    if await cursor.fetchone() is not None:
        raise HTTPException(status_code=409, detail="Operation was erased")
    previous = await load_previous_turns(conn, request)
    memories = []
    if request.branch_id and request.actor_sim_id:
        scope = request.branch_id, request.actor_sim_id, request.sim_id
        memories = await recall_events(conn, *scope)
        words = memory_terms(request.prompt)
        if PROVIDER and words:
            already_recalled = {(row["player_message"], row["recipient_reply"]) for row in [*previous, *memories]}
            for hit in await read_memory(conn, *scope, words, 5):
                if (hit["player_message"], hit["recipient_reply"]) not in already_recalled:
                    memories.append(dict(hit, provenance="dialogue_excerpt"))
                    break
    cursor = await conn.execute(
        """INSERT INTO townwhisper_turn_job (operation_id, request, status) VALUES (%s, %s, 'pending')
           ON CONFLICT (operation_id) DO UPDATE SET status = 'pending', updated_at = clock_timestamp()
           WHERE townwhisper_turn_job.request = EXCLUDED.request RETURNING operation_id""",
        (request.operation_id, Jsonb(payload)),
    )
    if await cursor.fetchone() is None:
        raise HTTPException(status_code=409, detail="Operation ID already used")
    story = None
    story_notes = None
    if request.use_story and request.branch_id and request.actor_sim_id:
        story_notes = (await load_story(conn, request.branch_id, request.sim_id)).model_dump()
        story = dict(story_notes)
        profile = await load_sim_profile(conn, request.branch_id, request.sim_id)
        story.update({key: profile[key] for key in ("clothing", "behavior_rules", "habits", "goals", "secrets")
                      if profile.get(key)})
    v2_context = None
    if request.branch_id and request.actor_sim_id and request.game_context:
        seen_cursor = await conn.execute(
            """SELECT max(created_at) FROM phase0_turn
               WHERE request->>'branch_id' = %s
                 AND ((request->>'actor_sim_id' = %s AND request->>'sim_id' = %s)
                      OR (request->>'actor_sim_id' = %s AND request->>'sim_id' = %s))""",
            (str(request.branch_id), request.actor_sim_id, request.sim_id,
             request.sim_id, request.actor_sim_id),
        )
        seen_row = await seen_cursor.fetchone()
        last_seen_at = seen_row[0] if seen_row else None
        v2_context = await enrich_turn_input(
            conn,
            branch_id=request.branch_id,
            actor_sim_id=request.actor_sim_id,
            sim_id=request.sim_id,
            player_message=request.prompt,
            game_context=request.game_context.model_dump(mode="json", exclude_none=True),
            story_notes=story_notes,
            previous_turns=previous,
            legacy_memories=memories,
            last_seen_at=last_seen_at,
            channel=request.channel or "in_person",
            speech_style=request.speech_style or "normal",
            autonomous_opening=bool(request.autonomous),
            plans_allowed=request.plans_allowed,
            reply_language=request.reply_language,
            game_minute=request.game_minute or 0,
            gossip_enabled=bool(RUNTIME_FLAGS.get("gossip_enabled", True)),
        )
    meeting_reply = None
    phrase = request.prompt.casefold().replace("ё", "е").strip(" !?.")
    if (request.channel == "phone" and request.branch_id and request.actor_sim_id and not request.autonomous
            and MEETING_FOLLOWUP.match(phrase)):
        meeting = await latest_meeting(conn, request.branch_id, request.actor_sim_id, request.sim_id)
        meeting_reply = meeting_followup_reply(meeting)
    return previous, memories, story, meeting_reply, v2_context


async def generate_pending(pending):
    if (not PROVIDER or len(pending) == 1
            or any(meeting_reply or not turn.game_context or not adult_pair(turn.game_context.actor_age, turn.game_context.age)
                   for turn, _, _, _, _, meeting_reply, _ in pending)):
        return [TurnResponse(operation_id=turn.operation_id, source="meeting", reply=meeting_reply)
                if meeting_reply else await generate(turn, previous, memories, story, v2_context=v2_context)
                for turn, _, previous, memories, story, meeting_reply, v2_context in pending]
    first = pending[0][0]
    model_input = {
        "player_message": first.prompt,
        "speech_style": first.speech_style or "normal",
        "speakers": [{
            "speaker": slot,
            "character_context": turn.game_context.model_dump(mode="json", exclude_none=True) if turn.game_context else None,
            "character": v2_context.get("character") if v2_context else None,
            "story_data": story,
            "story_and_persona": v2_context.get("story_and_persona") if v2_context else None,
            "plans_allowed": turn.plans_allowed,
            "reply_language": turn.reply_language,
            "previous_turns": previous,
            "remembered_dialogue": memories,
            "memories": v2_context.get("memories") if v2_context else [],
        } for slot, (turn, _, previous, memories, story, _, v2_context) in enumerate(pending, 1)],
    }
    try:
        replies = await request_reply(PROVIDER, model_input, count=len(pending))
    except (ProviderBudgetExhausted, InvalidProviderReply) as error:
        if not DEV:
            raise HTTPException(status_code=502, detail="Dialogue unavailable") from None
        logger.warning("Using scene fixture: %s", error)
        return [fixture_reply(turn, previous, memories) for turn, _, previous, memories, _, _, _ in pending]
    except ProviderError as error:
        logger.warning("Scene provider failed: %s", error)
        raise HTTPException(status_code=502, detail="Dialogue provider failed") from None
    return [model_turn(turn, row) for (turn, _, _, _, _, _, _), row in zip(pending, replies, strict=True)]


@app.post("/v1/dialogue/turn", response_model=TurnResponse, response_model_exclude_none=True)
async def create_turn(request: TurnRequest, authorization: str = Header(default="")) -> TurnResponse:
    require_local_token(authorization)
    if request.channel == "phone" and (not request.branch_id or not request.actor_sim_id
                                        or request.actor_sim_id == request.sim_id):
        raise HTTPException(status_code=422, detail="Phone messages require a saved pair")
    return (await store_turns([request]))[0]


@app.post("/v1/dialogue/action-receipt")
async def action_receipt(request: ActionReceipt, authorization: str = Header(default="")):
    require_local_token(authorization)
    try:
        async with await psycopg.AsyncConnection.connect(DSN, connect_timeout=3) as conn:
            outcome = await store_action_receipt(conn, request)
    except psycopg.Error as error:
        logger.warning("Action receipt failed (%s, SQLSTATE %s)", type(error).__name__, error.sqlstate)
        raise HTTPException(status_code=503, detail="Dialogue storage unavailable") from None
    if outcome is None:
        raise HTTPException(status_code=409, detail="Action receipt does not match the stored turn")
    return {"outcome": outcome}


@app.post("/v1/dialogue/scene", response_model=SceneResponse, response_model_exclude_none=True)
async def create_scene(request: SceneRequest, authorization: str = Header(default="")) -> SceneResponse:
    require_local_token(authorization)
    turns = request.turns
    first = turns[0]
    if (not first.actor_sim_id or first.scene_id is None or first.speech_style not in (None, "normal", "shout") or
            len({turn.operation_id for turn in turns}) != len(turns) or
            len({turn.sim_id for turn in turns}) != len(turns) or
            any(turn.autonomous or turn.channel or turn.sim_id == first.actor_sim_id or
                (turn.actor_sim_id, turn.branch_id, turn.scene_id, turn.prompt, turn.speech_style) !=
                (first.actor_sim_id, first.branch_id, first.scene_id, first.prompt, first.speech_style)
                for turn in turns)):
        raise HTTPException(status_code=422, detail="Invalid scene participants or scope")
    return SceneResponse(replies=await store_turns(turns))


@app.post("/v1/studio/game-ui-settings")
async def game_ui_settings(authorization: str = Header(default="")):
    require_local_token(authorization)
    async with await psycopg.AsyncConnection.connect(DSN, connect_timeout=3) as conn:
        cursor = await conn.execute(
            "SELECT payload FROM townwhisper_runtime_config WHERE config_key = 'ui_settings'"
        )
        row = await cursor.fetchone()
        return row[0] if row and isinstance(row[0], dict) else {}


@asynccontextmanager
async def phone_connection():
    async with await psycopg.AsyncConnection.connect(DSN, connect_timeout=3) as conn:
        yield conn


install_phone(
    app, TOKEN, TurnRequest, create_turn, get_memory, MemoryRequest, bool(PROVIDER),
    get_conn=phone_connection,
    get_provider=lambda: PROVIDER,
    runtime_flags=RUNTIME_FLAGS,
)


def run(server, **kwargs):
    # Psycopg async I/O requires a selector loop on Windows.
    loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    asyncio.run(server.serve(**kwargs), loop_factory=loop_factory)


if __name__ == "__main__":
    run(uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=8765)))
