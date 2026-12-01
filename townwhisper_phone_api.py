import hmac
import secrets
from pathlib import Path
from time import monotonic
from typing import Annotated
from uuid import UUID

from fastapi import Header, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field


PHONE_UI = Path(__file__).parent / "ui" / "phone"
SIM_ID = Annotated[str, Field(pattern=r"^[0-9]{1,20}$")]
LEASE_SECONDS = 12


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
    prompt: str = Field(min_length=1, max_length=240)


def install_phone(app, game_token, turn_request_type, create_turn, get_memory, memory_request_type, model_enabled):
    ui_token = secrets.token_urlsafe(32)
    session = None
    expires_at = 0.0
    previous_turns = {}
    in_flight = set()

    def authorize(actual, expected):
        if not hmac.compare_digest(actual.encode(), expected.encode()):
            raise HTTPException(401, "Authentication required")

    def current(session_id=None):
        if session is None or monotonic() >= expires_at or (session_id and session.session_id != session_id):
            return None
        return session

    app.mount("/phone/assets", StaticFiles(directory=PHONE_UI), name="phone-assets")

    @app.get("/phone", response_class=HTMLResponse)
    async def phone_page():
        html = (PHONE_UI / "index.html").read_text(encoding="utf-8").replace("__PHONE_TOKEN__", ui_token)
        return HTMLResponse(html, headers={
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'",
        })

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
        authorize(x_townwhisper_token, ui_token)
        active = current()
        return {"model_enabled": model_enabled, "session": active.model_dump(
            exclude={"branch_id": True, "contacts": {"__all__": {"game_context"}}}
        ) if active else None}

    @app.post("/v1/phone/message")
    async def send_phone_message(data: PhoneMessage, x_townwhisper_token: str = Header(default="")):
        authorize(x_townwhisper_token, ui_token)
        active = current(data.session_id)
        if active is None:
            raise HTTPException(409, "Open Townwhisper from the game again")
        contact = next((entry for entry in active.contacts if entry.sim_id == data.sim_id), None)
        if contact is None:
            raise HTTPException(404, "Contact unavailable")
        key = (data.session_id, data.sim_id)
        if key in in_flight:
            raise HTTPException(409, "A reply is already pending")
        prior = previous_turns.get(data.sim_id)
        if prior and prior[0] == data.operation_id:
            if prior[1] != data.prompt:
                raise HTTPException(409, "Operation ID already used")
            return prior[2]
        request = turn_request_type(
            schema_version=1, actor_sim_id=active.actor_sim_id, sim_id=data.sim_id, branch_id=active.branch_id,
            operation_id=data.operation_id, previous_operation_id=prior[0] if prior else None,
            prompt=data.prompt, game_context=contact.game_context,
        )
        in_flight.add(key)
        try:
            response = await create_turn(request, authorization="Bearer " + game_token)
            if current(data.session_id) is not active:
                raise HTTPException(409, "Game context changed")
            previous_turns[data.sim_id] = (data.operation_id, data.prompt, response)
            return response
        finally:
            in_flight.discard(key)

    @app.get("/v1/phone/history")
    async def phone_history(session_id: UUID, sim_id: SIM_ID, x_townwhisper_token: str = Header(default="")):
        authorize(x_townwhisper_token, ui_token)
        active = current(session_id)
        if active is None:
            raise HTTPException(409, "Open Townwhisper from the game again")
        if not any(contact.sim_id == sim_id for contact in active.contacts):
            raise HTTPException(404, "Contact unavailable")
        if active.branch_id is None:
            return {"turns": []}
        query = memory_request_type(branch_id=active.branch_id, actor_sim_id=active.actor_sim_id, sim_id=sim_id)
        history = await get_memory(query, authorization="Bearer " + game_token)
        if current(session_id) is not active:
            raise HTTPException(409, "Game context changed")
        return {"turns": [turn for turn in history.turns if not (
            turn.recipient_reply.startswith("Тестовый контекст:")
            or turn.recipient_reply == "Local test reply. Dialogue persistence is active."
        )]}
