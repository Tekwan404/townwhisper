"""TownWhisper v3.5 — Co-op Multiplayer FastAPI Router (`/v1/coop/*`)."""

from __future__ import annotations

from typing import Any, Callable
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from townwhisper_coop import (
    authenticate_member,
    create_coop_invite,
    create_room,
    get_coop_invite,
    get_room_state,
    heartbeat_member,
    is_room_member,
    join_room_by_code,
    leave_room,
    post_coop_message,
    respond_coop_invite,
    room_exists,
)
from townwhisper_provider import safe_text


class CreateRoomPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    room_name: str = Field(min_length=1, max_length=80)
    player_id: str = Field(min_length=1, max_length=64)
    display_name: str = Field(min_length=1, max_length=64)
    shared_branch_id: UUID | None = None
    allow_shared_feed: bool = True
    allow_shared_gossip: bool = True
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


class CoopLeavePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    room_id: UUID


def build_coop_router(
    *,
    authorize_ui: Callable[[str], None],
    get_conn: Callable[[], Any],
    authorize_client: Callable[[str, str], None] | None = None,
) -> APIRouter:
    def require_auth(
        x_townwhisper_token: str = Header(default=""),
        authorization: str = Header(default=""),
    ) -> None:
        if authorize_client is not None:
            authorize_client(x_townwhisper_token, authorization)
        else:
            authorize_ui(x_townwhisper_token)

    router = APIRouter(prefix="/v1/coop", tags=["coop"], dependencies=[Depends(require_auth)])

    async def require_member(conn, room_id: UUID, member_token: str) -> dict[str, Any]:
        if not await room_exists(conn, room_id):
            raise HTTPException(404, "Комната не найдена")
        if not member_token:
            raise HTTPException(401, "Требуется токен участника комнаты")
        member = await authenticate_member(conn, room_id, member_token)
        if member is None:
            raise HTTPException(403, "Доступ только для участников комнаты")
        return member

    @router.post("/rooms")
    async def api_create_room(data: CreateRoomPayload):
        if not safe_text(data.room_name) or not safe_text(data.display_name):
            raise HTTPException(422, "Invalid text")
        async with get_conn() as conn:
            room = await create_room(
                conn,
                room_name=data.room_name,
                host_player_id=data.player_id,
                host_display_name=data.display_name,
                shared_branch_id=data.shared_branch_id,
                allow_shared_feed=data.allow_shared_feed,
                allow_shared_gossip=data.allow_shared_gossip,
                active_sim_id=data.active_sim_id,
                active_sim_name=data.active_sim_name,
                current_lot=data.current_lot,
            )
            await conn.commit()
        return room

    @router.post("/rooms/join")
    async def api_join_room(data: JoinRoomPayload):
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
    async def api_heartbeat(
        data: HeartbeatPayload,
        x_coop_member_token: str = Header(default=""),
    ):
        async with get_conn() as conn:
            member = await require_member(conn, data.room_id, x_coop_member_token)
            if data.player_id != member["player_id"]:
                raise HTTPException(403, "Нельзя обновлять чужое присутствие")
            await heartbeat_member(
                conn,
                room_id=data.room_id,
                player_id=member["player_id"],
                display_name=data.display_name,
                active_sim_id=data.active_sim_id,
                active_sim_name=data.active_sim_name,
                current_lot=data.current_lot,
                mood=data.mood,
            )
            await conn.commit()
        return {"ok": True}

    @router.get("/state")
    async def api_room_state(
        room_id: UUID,
        x_coop_member_token: str = Header(default=""),
    ):
        async with get_conn() as conn:
            await require_member(conn, room_id, x_coop_member_token)
            state = await get_room_state(conn, room_id)
        if not state:
            raise HTTPException(404, "Комната не найдена")
        return state

    @router.post("/message")
    async def api_coop_message(
        data: CoopMessagePayload,
        x_coop_member_token: str = Header(default=""),
    ):
        if not safe_text(data.body):
            raise HTTPException(422, "Invalid text")
        if data.mode not in ("ic", "ooc"):
            raise HTTPException(403, "Системные сообщения создаёт только сервер")
        async with get_conn() as conn:
            member = await require_member(conn, data.room_id, x_coop_member_token)
            if data.sender_player_id != member["player_id"]:
                raise HTTPException(403, "Подмена автора сообщения запрещена")
            mid = await post_coop_message(
                conn,
                room_id=data.room_id,
                sender_player_id=member["player_id"],
                sender_name=data.sender_name or member["display_name"],
                sim_name=data.sim_name,
                mode=data.mode,
                emotion=data.emotion,
                body=data.body,
            )
            await conn.commit()
        return {"message_id": str(mid)}

    @router.post("/invite")
    async def api_coop_invite(
        data: CoopInvitePayload,
        x_coop_member_token: str = Header(default=""),
    ):
        async with get_conn() as conn:
            member = await require_member(conn, data.room_id, x_coop_member_token)
            if data.from_player_id != member["player_id"]:
                raise HTTPException(403, "Нельзя отправлять приглашение от чужого лица")
            if not await is_room_member(conn, data.room_id, data.to_player_id):
                raise HTTPException(404, "Получатель не состоит в этой комнате")
            iid = await create_coop_invite(
                conn,
                room_id=data.room_id,
                from_player_id=member["player_id"],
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
        invite_id: UUID,
        data: CoopInviteRespondPayload,
        x_coop_member_token: str = Header(default=""),
    ):
        async with get_conn() as conn:
            member = await require_member(conn, data.room_id, x_coop_member_token)
            invite = await get_coop_invite(conn, data.room_id, invite_id)
            if not invite:
                raise HTTPException(404, "Приглашение не найдено")
            if invite["to_player_id"] != member["player_id"]:
                raise HTTPException(403, "Ответить может только получатель приглашения")
            res = await respond_coop_invite(conn, data.room_id, invite_id, data.accept)
            await conn.commit()
        if not res:
            raise HTTPException(404, "Приглашение не найдено или уже обработано")
        return res

    @router.post("/leave")
    async def api_coop_leave(
        data: CoopLeavePayload,
        x_coop_member_token: str = Header(default=""),
    ):
        async with get_conn() as conn:
            member = await require_member(conn, data.room_id, x_coop_member_token)
            res = await leave_room(conn, data.room_id, member["player_id"], member["display_name"])
            await conn.commit()
        return res

    return router
