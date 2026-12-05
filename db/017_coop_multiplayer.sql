-- TownWhisper v3.5: Co-op Multiplayer Rooms, Presence, Shared Chat & Cross-Player Invites
-- Safe, idempotent migration (PostgreSQL 17+) — ready for local Docker or remote VPS deployment.

CREATE TABLE IF NOT EXISTS townwhisper_coop_rooms (
    room_id UUID PRIMARY KEY,
    invite_code TEXT NOT NULL UNIQUE,
    room_name TEXT NOT NULL,
    shared_branch_id UUID NOT NULL,
    host_player_id TEXT NOT NULL,
    allow_shared_feed BOOLEAN NOT NULL DEFAULT true,
    allow_shared_gossip BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS townwhisper_coop_players (
    room_id UUID NOT NULL REFERENCES townwhisper_coop_rooms(room_id) ON DELETE CASCADE,
    player_id TEXT NOT NULL,
    display_name TEXT NOT NULL,
    active_sim_id TEXT NOT NULL DEFAULT '',
    active_sim_name TEXT NOT NULL DEFAULT '',
    current_lot TEXT NOT NULL DEFAULT '',
    mood TEXT NOT NULL DEFAULT 'fine',
    last_heartbeat TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (room_id, player_id)
);

CREATE TABLE IF NOT EXISTS townwhisper_coop_messages (
    message_id UUID PRIMARY KEY,
    room_id UUID NOT NULL REFERENCES townwhisper_coop_rooms(room_id) ON DELETE CASCADE,
    sender_player_id TEXT NOT NULL,
    sender_name TEXT NOT NULL,
    sim_name TEXT NOT NULL DEFAULT '',
    mode TEXT NOT NULL DEFAULT 'ic', -- ic (in-character as Sim) | ooc (player chat) | system
    emotion TEXT NOT NULL DEFAULT 'neutral',
    body TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_tw_coop_messages_room
    ON townwhisper_coop_messages (room_id, created_at DESC);

CREATE TABLE IF NOT EXISTS townwhisper_coop_invites (
    invite_id UUID PRIMARY KEY,
    room_id UUID NOT NULL REFERENCES townwhisper_coop_rooms(room_id) ON DELETE CASCADE,
    from_player_id TEXT NOT NULL,
    from_sim_name TEXT NOT NULL,
    to_player_id TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'visit', -- visit | scene | date
    lot_name TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending', -- pending | accepted | declined
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
