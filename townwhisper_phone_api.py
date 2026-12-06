"""TownWhisper v3.5 — Phone, Studio & Co-op Multiplayer Web Host."""

from __future__ import annotations

import hmac
import secrets
from pathlib import Path
from time import monotonic
from typing import Annotated, Any, Callable
from uuid import UUID

from fastapi import Header, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from townwhisper_coop_api import build_coop_router
from townwhisper_memory import read_phone_thread
from townwhisper_studio_api import build_studio_router

PHONE_UI = Path(__file__).parent / "ui" / "phone"
SIM_ID = Annotated[str, Field(pattern=r"^[0-9]{1,20}$")]
LEASE_SECONDS = 18


class Contact(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sim_id: SIM_ID
    name: str = Field(min_length=1, max_length=128)
    friendship: float = Field(allow_inf_nan=False)
    romance: float = Field(allow_inf_nan=False)
    game_context: dict


class PhoneSession(BaseModel):
    model_config = ConfigDict(extra="forbid")
    session_id: UUID
    actor_sim_id: SIM_ID
    actor_name: str = Field(min_length=1, max_length=128)
    branch_id: UUID | None = None
    selected: SIM_ID | None = None
    contacts: list[Contact] = Field(max_length=60)


class PhoneLease(BaseModel):
    session_id: UUID
    active: bool


class PhoneMessage(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    session_id: UUID
    operation_id: UUID
    sim_id: SIM_ID
    prompt: str = Field(min_length=1, max_length=280)


def install_phone(
    app,
    game_token: str,
    turn_request_type,
    create_turn,
    get_memory,
    memory_request_type,
    model_enabled: bool,
    *,
    get_conn: Callable[[], Any] | None = None,
    get_provider: Callable[[], Any] | None = None,
    runtime_flags: dict[str, Any] | None = None,
):
    ui_token = secrets.token_urlsafe(32)
    session: PhoneSession | None = None
    expires_at = 0.0
    previous_turns: dict[str, tuple[UUID, str, Any]] = {}
    in_flight: set[tuple[UUID, str]] = set()
    flags = runtime_flags if runtime_flags is not None else {
        "gossip_enabled": True,
        "reflections_enabled": True,
        "show_thoughts": True,
        "wickedwhims_enabled": False,
        "autonomy_cooldown": 120,
        "autonomy_limit": 4,
        "reply_language": "auto",
    }

    def authorize(actual: str, expected: str):
        if not hmac.compare_digest(actual.encode(), expected.encode()):
            raise HTTPException(401, "Authentication required")

    def authorize_ui(actual: str):
        authorize(actual, ui_token)

    def authorize_client(x_townwhisper_token: str = "", authorization: str = ""):
        if x_townwhisper_token:
            authorize(x_townwhisper_token, ui_token)
            return
        if authorization:
            authorize(authorization, "Bearer " + game_token)
            return
        raise HTTPException(401, "Authentication required")

    def current(session_id: UUID | None = None):
        if session is None or monotonic() >= expires_at or (session_id and session.session_id != session_id):
            return None
        return session

    if PHONE_UI.exists():
        app.mount("/phone/assets", StaticFiles(directory=PHONE_UI), name="phone-assets")

    if get_conn is not None and get_provider is not None:
        app.include_router(
            build_studio_router(
                authorize_ui=authorize_ui,
                authorize_client=authorize_client,
                get_conn=get_conn,
                get_provider=get_provider,
                runtime_flags=flags,
            )
        )
        app.include_router(
            build_coop_router(
                authorize_ui=authorize_ui,
                authorize_client=authorize_client,
                get_conn=get_conn,
            )
        )

    @app.get("/phone", response_class=HTMLResponse)
    async def phone_page():
        html = (PHONE_UI / "index.html").read_text(encoding="utf-8").replace("__PHONE_TOKEN__", ui_token)
        return HTMLResponse(
            html,
            headers={
                "Cache-Control": "no-store",
                "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'",
            },
        )

    @app.post("/v1/phone/session")
    async def open_phone(data: PhoneSession, authorization: str = Header(default="")):
        nonlocal session, expires_at
        authorize(authorization, "Bearer " + game_token)
        session = data
        expires_at = monotonic() + LEASE_SECONDS
        previous_turns.clear()
        return {"opened": True}

    @app.post("/v1/phone/lease")
    async def refresh_phone(data: PhoneLease, authorization: str = Header(default="")):
        nonlocal expires_at
        authorize(authorization, "Bearer " + game_token)
        if session is not None and session.session_id == data.session_id and expires_at > monotonic():
            expires_at = monotonic() + LEASE_SECONDS if data.active else 0
        return {"active": current(data.session_id) is not None}

    @app.get("/v1/phone/state")
    async def phone_state(x_townwhisper_token: str = Header(default="")):
        authorize_ui(x_townwhisper_token)
        active = current()
        if not active:
            return {"model_enabled": model_enabled, "session": None, "studio_ready": get_conn is not None}
        contacts_view = []
        for c in active.contacts:
            ctx = c.game_context or {}
            contacts_view.append(
                {
                    "sim_id": c.sim_id,
                    "name": c.name,
                    "friendship": c.friendship,
                    "romance": c.romance,
                    "mood": ctx.get("mood", "fine"),
                    "mood_reason": ctx.get("mood_reason", ""),
                    "location": ctx.get("location", ""),
                    "game_time": ctx.get("game_time", ""),
                    "weather": ctx.get("weather", ""),
                    "traits": (ctx.get("personality_traits") or [])[:6],
                    "current_activity": ctx.get("current_activity", ""),
                    "nearby": (ctx.get("nearby") or [])[:6],
                    "romance_context": ctx.get("romance_context") or {},
                }
            )
        return {
            "model_enabled": model_enabled,
            "studio_ready": get_conn is not None,
            "coop_ready": get_conn is not None,
            "session": {
                "session_id": str(active.session_id),
                "actor_sim_id": active.actor_sim_id,
                "actor_name": active.actor_name,
                "branch_id": str(active.branch_id) if active.branch_id else None,
                "selected": active.selected,
                "contacts": contacts_view,
            },
        }

    @app.post("/v1/phone/message")
    async def send_phone_message(data: PhoneMessage, x_townwhisper_token: str = Header(default="")):
        authorize_ui(x_townwhisper_token)
        active = current(data.session_id)
        if active is None:
            raise HTTPException(409, "Откройте Townwhisper в игре заново")
        contact = next((entry for entry in active.contacts if entry.sim_id == data.sim_id), None)
        if contact is None:
            raise HTTPException(404, "Контакт недоступен")
        key = (data.session_id, data.sim_id)
        if key in in_flight:
            raise HTTPException(409, "Сим уже отвечает на прошлое сообщение")
        prior = previous_turns.get(data.sim_id)
        if prior and prior[0] == data.operation_id:
            if prior[1] != data.prompt:
                raise HTTPException(409, "Operation ID already used")
            return prior[2]
        request = turn_request_type(
            schema_version=1,
            actor_sim_id=active.actor_sim_id,
            sim_id=data.sim_id,
            branch_id=active.branch_id,
            operation_id=data.operation_id,
            previous_operation_id=prior[0] if prior else None,
            prompt=data.prompt,
            game_context=contact.game_context,
            use_story=True,
            channel="phone" if active.branch_id is not None else None,
        )
        in_flight.add(key)
        try:
            response = await create_turn(request, authorization="Bearer " + game_token)
            if current(data.session_id) is not active:
                raise HTTPException(409, "Игровой контекст изменился")
            previous_turns[data.sim_id] = (data.operation_id, data.prompt, response)
            return response
        finally:
            in_flight.discard(key)

    @app.get("/v1/phone/history")
    async def phone_history(session_id: UUID, sim_id: SIM_ID, x_townwhisper_token: str = Header(default="")):
        authorize_ui(x_townwhisper_token)
        active = current(session_id)
        if active is None:
            raise HTTPException(409, "Откройте Townwhisper в игре заново")
        if not any(contact.sim_id == sim_id for contact in active.contacts):
            raise HTTPException(404, "Контакт недоступен")
        if active.branch_id is None:
            return {"messages": [], "turns": []}
        if get_conn is not None:
            async with get_conn() as conn:
                raw_messages = await read_phone_thread(
                    conn, active.branch_id, active.actor_sim_id, sim_id,
                    details=True, include_operations=True,
                )
            if current(session_id) is not active:
                raise HTTPException(409, "Игровой контекст изменился")
            filtered = [
                msg
                for msg in raw_messages
                if not (
                    str(msg.get("body") or "").startswith("Тестовый контекст:")
                    or msg.get("body") == "Local test reply. Dialogue persistence is active."
                )
            ]
            return {
                "messages": filtered,
                "turns": [
                    {
                        "player_message": msg["body"] if msg.get("outgoing") else "",
                        "recipient_reply": "" if msg.get("outgoing") else msg.get("body", ""),
                    }
                    for msg in filtered
                    if msg.get("body")
                ],
            }
        query = memory_request_type(branch_id=active.branch_id, actor_sim_id=active.actor_sim_id, sim_id=sim_id)
        history = await get_memory(query, authorization="Bearer " + game_token)
        if current(session_id) is not active:
            raise HTTPException(409, "Игровой контекст изменился")
        turns = [
            turn
            for turn in reversed(history.turns)
            if not (
                turn.recipient_reply.startswith("Тестовый контекст:")
                or turn.recipient_reply == "Local test reply. Dialogue persistence is active."
            )
        ]
        messages = []
        for t in turns:
            if t.player_message:
                messages.append({"outgoing": True, "body": t.player_message})
            if t.recipient_reply:
                messages.append({"outgoing": False, "body": t.recipient_reply})
        return {"messages": messages, "turns": turns}
