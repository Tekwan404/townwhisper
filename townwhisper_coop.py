"""TownWhisper v3.5 — Co-op Multiplayer Engine (Shared Rooms, Presence, IC/OOC Chat & Cross-Player Invites).

Two or more players connected to the same TownWhisper PostgreSQL + FastAPI server
join a room via a 6-character invite code (e.g. `TW-7K9P`).
Once in a room:
- Both players can share a `shared_branch_id` so TownFeed posts, gossip, and NPC memories sync!
- Each player sees who is online, which Sim they control, their mood, and what lot they are on.
- Players can chat IC (in-character as their Sims with expressive mood bubbles) or OOC,
  and send cross-player visit/scene invitations.
"""

from __future__ import annotations

import secrets
import string
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID, uuid4

ONLINE_WINDOW_SECONDS = 45
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def generate_invite_code() -> str:
    suffix = "".join(secrets.choice(CODE_ALPHABET) for _ in range(4))
    return f"TW-{suffix}"


async def create_room(
    conn,
    *,
    room_name: str,
    host_player_id: str,
    host_display_name: str,
    shared_branch_id: UUID | None = None,
    active_sim_id: str = "",
    active_sim_name: str = "",
    current_lot: str = "",
) -> dict[str, Any]:
    room_id = uuid4()
    branch_id = shared_branch_id or uuid4()
    code = generate_invite_code()

    await conn.execute(
        """INSERT INTO townwhisper_coop_rooms (room_id, invite_code, room_name, shared_branch_id, host_player_id)
           VALUES (%s, %s, %s, %s, %s)""",
        (room_id, code, room_name.strip()[:80] or "Общий город", branch_id, host_player_id),
    )
    await upsert_player(
        conn,
        room_id=room_id,
        player_id=host_player_id,
        display_name=host_display_name,
        active_sim_id=active_sim_id,
        active_sim_name=active_sim_name,
        current_lot=current_lot,
        mood="happy",
    )
    await post_coop_message(
        conn,
        room_id=room_id,
        sender_player_id=host_player_id,
        sender_name=host_display_name,
        sim_name=active_sim_name,
        mode="system",
        body=f"{host_display_name} создал(а) общую комнату «{room_name.strip()[:80] or 'Общий город'}» (код {code}).",
    )
    return {
        "room_id": str(room_id),
        "invite_code": code,
        "room_name": room_name.strip()[:80] or "Общий город",
        "shared_branch_id": str(branch_id),
    }


async def join_room_by_code(
    conn,
    *,
    invite_code: str,
    player_id: str,
    display_name: str,
    active_sim_id: str = "",
    active_sim_name: str = "",
    current_lot: str = "",
) -> dict[str, Any] | None:
    code = invite_code.strip().upper()
    cursor = await conn.execute(
        """SELECT room_id, invite_code, room_name, shared_branch_id, host_player_id
           FROM townwhisper_coop_rooms WHERE invite_code = %s""",
        (code,),
    )
    row = await cursor.fetchone()
    if not row:
        return None
    room_id, code_db, name, branch_id, host_id = row
    await upsert_player(
        conn,
        room_id=room_id,
        player_id=player_id,
        display_name=display_name,
        active_sim_id=active_sim_id,
        active_sim_name=active_sim_name,
        current_lot=current_lot,
        mood="happy",
    )
    await post_coop_message(
        conn,
        room_id=room_id,
        sender_player_id=player_id,
        sender_name=display_name,
        sim_name=active_sim_name,
        mode="system",
        body=f"{display_name} присоединился(лась) к городу ({active_sim_name or 'наблюдатель'}).",
    )
    return {
        "room_id": str(room_id),
        "invite_code": code_db,
        "room_name": name,
        "shared_branch_id": str(branch_id),
        "host_player_id": host_id,
    }


async def upsert_player(
    conn,
    *,
    room_id: UUID,
    player_id: str,
    display_name: str,
    active_sim_id: str = "",
    active_sim_name: str = "",
    current_lot: str = "",
    mood: str = "fine",
) -> None:
    await conn.execute(
        """INSERT INTO townwhisper_coop_players (
               room_id, player_id, display_name, active_sim_id, active_sim_name, current_lot, mood, last_heartbeat
           ) VALUES (%s, %s, %s, %s, %s, %s, %s, now())
           ON CONFLICT (room_id, player_id) DO UPDATE SET
               display_name = EXCLUDED.display_name,
               active_sim_id = EXCLUDED.active_sim_id,
               active_sim_name = EXCLUDED.active_sim_name,
               current_lot = EXCLUDED.current_lot,
               mood = EXCLUDED.mood,
               last_heartbeat = now()""",
        (room_id, player_id, display_name[:64], active_sim_id[:32], active_sim_name[:128], current_lot[:128], mood[:32]),
    )


async def post_coop_message(
    conn,
    *,
    room_id: UUID,
    sender_player_id: str,
    sender_name: str,
    sim_name: str = "",
    mode: str = "ic",
    emotion: str = "neutral",
    body: str,
) -> UUID:
    mid = uuid4()
    clean_mode = mode if mode in ("ic", "ooc", "system") else "ic"
    await conn.execute(
        """INSERT INTO townwhisper_coop_messages (
               message_id, room_id, sender_player_id, sender_name, sim_name, mode, emotion, body
           ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
        (mid, room_id, sender_player_id, sender_name[:64], sim_name[:128], clean_mode, emotion[:32], body.strip()[:420]),
    )
    return mid


async def create_coop_invite(
    conn,
    *,
    room_id: UUID,
    from_player_id: str,
    from_sim_name: str,
    to_player_id: str,
    kind: str = "visit",
    lot_name: str = "",
    note: str = "",
) -> UUID:
    inv_id = uuid4()
    clean_kind = kind if kind in ("visit", "scene", "date") else "visit"
    await conn.execute(
        """INSERT INTO townwhisper_coop_invites (
               invite_id, room_id, from_player_id, from_sim_name, to_player_id, kind, lot_name, note, status
           ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'pending')""",
        (inv_id, room_id, from_player_id, from_sim_name[:128], to_player_id, clean_kind, lot_name[:128], note.strip()[:200]),
    )
    return inv_id


async def respond_coop_invite(conn, room_id: UUID, invite_id: UUID, accept: bool) -> dict[str, Any] | None:
    status = "accepted" if accept else "declined"
    cursor = await conn.execute(
        """UPDATE townwhisper_coop_invites
           SET status = %s
           WHERE room_id = %s AND invite_id = %s AND status = 'pending'
           RETURNING invite_id, from_sim_name, kind, lot_name, status""",
        (status, room_id, invite_id),
    )
    row = await cursor.fetchone()
    if not row:
        return None
    return {
        "invite_id": str(row[0]),
        "from_sim_name": row[1],
        "kind": row[2],
        "lot_name": row[3],
        "status": row[4],
    }


async def get_room_state(conn, room_id: UUID, now: datetime | None = None) -> dict[str, Any] | None:
    cursor = await conn.execute(
        """SELECT room_id, invite_code, room_name, shared_branch_id, host_player_id, allow_shared_feed, allow_shared_gossip
           FROM townwhisper_coop_rooms WHERE room_id = %s""",
        (room_id,),
    )
    room = await cursor.fetchone()
    if not room:
        return None

    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(seconds=ONLINE_WINDOW_SECONDS)

    p_cur = await conn.execute(
        """SELECT player_id, display_name, active_sim_id, active_sim_name, current_lot, mood, last_heartbeat
           FROM townwhisper_coop_players WHERE room_id = %s ORDER BY last_heartbeat DESC""",
        (room_id,),
    )
    players = []
    for pid, name, sid, sname, lot, mood, hb in await p_cur.fetchall():
        hb_utc = hb.replace(tzinfo=timezone.utc) if hb.tzinfo is None else hb
        players.append(
            {
                "player_id": pid,
                "display_name": name,
                "active_sim_id": sid,
                "active_sim_name": sname,
                "current_lot": lot,
                "mood": mood,
                "online": hb_utc >= cutoff,
                "last_heartbeat": hb_utc.isoformat(),
            }
        )

    m_cur = await conn.execute(
        """SELECT message_id, sender_player_id, sender_name, sim_name, mode, emotion, body, created_at
           FROM townwhisper_coop_messages WHERE room_id = %s
           ORDER BY created_at DESC LIMIT 30""",
        (room_id,),
    )
    messages = [
        {
            "message_id": str(mid),
            "sender_player_id": spid,
            "sender_name": sname,
            "sim_name": sim_n,
            "mode": mode,
            "emotion": emo,
            "body": body,
            "created_at": created.isoformat(),
        }
        for mid, spid, sname, sim_n, mode, emo, body, created in reversed(await m_cur.fetchall())
    ]

    i_cur = await conn.execute(
        """SELECT invite_id, from_player_id, from_sim_name, to_player_id, kind, lot_name, note, status, created_at
           FROM townwhisper_coop_invites WHERE room_id = %s
           ORDER BY created_at DESC LIMIT 12""",
        (room_id,),
    )
    invites = [
        {
            "invite_id": str(iid),
            "from_player_id": fpid,
            "from_sim_name": fsname,
            "to_player_id": tpid,
            "kind": kind,
            "lot_name": lot,
            "note": note,
            "status": status,
            "created_at": created.isoformat(),
        }
        for iid, fpid, fsname, tpid, kind, lot, note, status, created in await i_cur.fetchall()
    ]

    return {
        "room_id": str(room[0]),
        "invite_code": room[1],
        "room_name": room[2],
        "shared_branch_id": str(room[3]),
        "host_player_id": room[4],
        "allow_shared_feed": bool(room[5]),
        "allow_shared_gossip": bool(room[6]),
        "players": players,
        "messages": messages,
        "invites": invites,
    }
