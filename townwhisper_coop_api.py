"""TownWhisper v3.5 — Co-op Multiplayer FastAPI Router (`/v1/coop/*`)."""

from __future__ import annotations

from typing import Any, Callable
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from townwhisper_coop import (
    create_coop_invite,
    create_room,
    get_room_state,
    join_room_by_code,
    post_coop_message,
    respond_coop_invite,
    upsert_player,
)
from townwhisper_provider import safe_text


class CreateRoomPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    room_name: str = Field(min_length=1, max_length=80)
    player_id: str = Field(min_length=1, max_length=64)
    display_name: str = Field(min_length=1, max_length=64)
    shared_branch_id: UUID | None = None
    active_sim_id: str = Field(default="", max_length=32)
    active_sim_name: str = Field(default="", max_length=128)
    current_lot: str = Field(default="", max_length=128)


class JoinRoomPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    invite_code: str = Field(min_length=4, max_length=16)
    player_id: str = Field(min_length=1, max_length=64)
    display_name: str = Field(min_length=1, max_length=64)
    active_sim_id: str = Field(default="", max_length=32)
    active_sim_name: str = Field(default="", max_length=128)
    current_lot: str = Field(default="", max_length=128)


class HeartbeatPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    room_id: UUID
    player_id: str = Field(min_length=1, max_length=64)
    display_name: str = Field(min_length=1, max_length=64)
    active_sim_id: str = Field(default="", max_length=32)
    active_sim_name: str = Field(default="", max_length=128)
    current_lot: str = Field(default="", max_length=128)
    mood: str = Field(default="fine", max_length=32)


class CoopMessagePayload(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    room_id: UUID
    sender_player_id: str = Field(min_length=1, max_length=64)
    sender_name: str = Field(min_length=1, max_length=64)
    sim_name: str = Field(default="", max_length=128)
    mode: str = Field(default="ic")
    emotion: str = Field(default="neutral", max_length=32)
    body: str = Field(min_length=1, max_length=420)


class CoopInvitePayload(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    room_id: UUID
    from_player_id: str = Field(min_length=1, max_length=64)
    from_sim_name: str = Field(min_length=1, max_length=128)
    to_player_id: str = Field(min_length=1, max_length=64)
    kind: str = Field(default="visit")
    lot_name: str = Field(default="", max_length=128)
    note: str = Field(default="", max_length=200)


class CoopInviteRespondPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    room_id: UUID
    accept: bool


def build_coop_router(
    *,
    authorize_ui: Callable[[str], None],
    get_conn: Callable[[], Any],
) -> APIRouter:
    router = APIRouter(prefix="/v1/coop", tags=["coop"])

    @router.post("/rooms")
    async def api_create_room(data: CreateRoomPayload, x_townwhisper_token: str = Header(default="")):
        authorize_ui(x_townwhisper_token)
        if not safe_text(data.room_name) or not safe_text(data.display_name):
            raise HTTPException(422, "Invalid text")
        async with get_conn() as conn:
            room = await create_room(
                conn,
                room_name=data.room_name,
                host_player_id=data.player_id,
                host_display_name=data.display_name,
                shared_branch_id=data.shared_branch_id,
                active_sim_id=data.active_sim_id,
                active_sim_name=data.active_sim_name,
                current_lot=data.current_lot,
            )
            await conn.commit()
        return room

    @router.post("/rooms/join")
    async def api_join_room(data: JoinRoomPayload, x_townwhisper_token: str = Header(default="")):
        authorize_ui(x_townwhisper_token)
        async with get_conn() as conn:
            room = await join_room_by_code(
                conn,
                invite_code=data.invite_code,
                player_id=data.player_id,
                display_name=data.display_name,
                active_sim_id=data.active_sim_id,
                active_sim_name=data.active_sim_name,
                current_lot=data.current_lot,
            )
            await conn.commit()
        if not room:
            raise HTTPException(404, "Комната с таким кодом не найдена")
        return room

    @router.post("/heartbeat")
    async def api_heartbeat(data: HeartbeatPayload, x_townwhisper_token: str = Header(default="")):
        authorize_ui(x_townwhisper_token)
        async with get_conn() as conn:
            await upsert_player(
                conn,
                room_id=data.room_id,
                player_id=data.player_id,
                display_name=data.display_name,
                active_sim_id=data.active_sim_id,
                active_sim_name=data.active_sim_name,
                current_lot=data.current_lot,
                mood=data.mood,
            )
            await conn.commit()
        return {"ok": True}

    @router.get("/state")
    async def api_room_state(room_id: UUID, x_townwhisper_token: str = Header(default="")):
        authorize_ui(x_townwhisper_token)
        async with get_conn() as conn:
            state = await get_room_state(conn, room_id)
        if not state:
            raise HTTPException(404, "Комната не найдена")
        return state

    @router.post("/message")
    async def api_coop_message(data: CoopMessagePayload, x_townwhisper_token: str = Header(default="")):
        authorize_ui(x_townwhisper_token)
        if not safe_text(data.body):
            raise HTTPException(422, "Invalid text")
        async with get_conn() as conn:
            mid = await post_coop_message(
                conn,
                room_id=data.room_id,
                sender_player_id=data.sender_player_id,
                sender_name=data.sender_name,
                sim_name=data.sim_name,
                mode=data.mode,
                emotion=data.emotion,
                body=data.body,
            )
            await conn.commit()
        return {"message_id": str(mid)}

    @router.post("/invite")
    async def api_coop_invite(data: CoopInvitePayload, x_townwhisper_token: str = Header(default="")):
        authorize_ui(x_townwhisper_token)
        async with get_conn() as conn:
            iid = await create_coop_invite(
                conn,
                room_id=data.room_id,
                from_player_id=data.from_player_id,
                from_sim_name=data.from_sim_name,
                to_player_id=data.to_player_id,
                kind=data.kind,
                lot_name=data.lot_name,
                note=data.note,
            )
            await conn.commit()
        return {"invite_id": str(iid)}

    @router.post("/invite/{invite_id}/respond")
    async def api_coop_invite_respond(
        invite_id: UUID, data: CoopInviteRespondPayload, x_townwhisper_token: str = Header(default="")
    ):
        authorize_ui(x_townwhisper_token)
        async with get_conn() as conn:
            res = await respond_coop_invite(conn, data.room_id, invite_id, data.accept)
            await conn.commit()
        if not res:
            raise HTTPException(404, "Приглашение не найдено или уже обработано")
        return res

    return router
