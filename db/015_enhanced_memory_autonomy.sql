-- TownWhisper 1.3.1: Rich Sim Profiles (with habits & goals), Weighted Episodic Memory,
-- Gossip Queue, Lot Atmosphere & Persistent UI/Runtime Settings.
-- Safe, idempotent migration (PostgreSQL 17+).

CREATE TABLE IF NOT EXISTS townwhisper_sim_profile (
    branch_id UUID NOT NULL,
    sim_id TEXT NOT NULL,
    behavior_rules TEXT NOT NULL DEFAULT '',
    habits TEXT NOT NULL DEFAULT '',
    goals TEXT NOT NULL DEFAULT '',
    secrets TEXT NOT NULL DEFAULT '',
    dynamic_summary TEXT NOT NULL DEFAULT '',
    impression_of_actor TEXT NOT NULL DEFAULT '',
    preset TEXT NOT NULL DEFAULT 'balanced',
    sliders JSONB NOT NULL DEFAULT '{"warmth": 50, "drama": 40, "verbosity": 50, "flirt_openness": 40, "autonomy_drive": 50}'::jsonb,
    autonomy_override TEXT NOT NULL DEFAULT 'default',
    asked_for_space_until BIGINT NOT NULL DEFAULT 0,
    reflection_accumulator INT NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (branch_id, sim_id)
);

-- Safe upgrade for databases created with earlier 015 revision
ALTER TABLE townwhisper_sim_profile ADD COLUMN IF NOT EXISTS habits TEXT NOT NULL DEFAULT '';
ALTER TABLE townwhisper_sim_profile ADD COLUMN IF NOT EXISTS goals TEXT NOT NULL DEFAULT '';

ALTER TABLE townwhisper_sim_profile
    ADD COLUMN IF NOT EXISTS habits TEXT NOT NULL DEFAULT '',
    ADD COLUMN IF NOT EXISTS goals TEXT NOT NULL DEFAULT '';

CREATE TABLE IF NOT EXISTS townwhisper_memory_v2 (
    memory_id UUID PRIMARY KEY,
    branch_id UUID NOT NULL,
    actor_sim_id TEXT NOT NULL,
    sim_id TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'dialogue', -- dialogue | reflection | promise | gossip | manual
    summary TEXT NOT NULL,
    thought TEXT NOT NULL DEFAULT '',
    emotion TEXT NOT NULL DEFAULT 'neutral',
    importance SMALLINT NOT NULL DEFAULT 2 CHECK (importance BETWEEN 1 AND 5),
    tags TEXT[] NOT NULL DEFAULT ARRAY[]::text[],
    witnesses TEXT[] NOT NULL DEFAULT ARRAY[]::text[],
    game_minute BIGINT,
    source_operation_id UUID,
    pinned BOOLEAN NOT NULL DEFAULT false,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_tw_memory_v2_pair
    ON townwhisper_memory_v2 (branch_id, actor_sim_id, sim_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_tw_memory_v2_sim
    ON townwhisper_memory_v2 (branch_id, sim_id, importance DESC, created_at DESC);

CREATE TABLE IF NOT EXISTS townwhisper_gossip_queue (
    gossip_id UUID PRIMARY KEY,
    branch_id UUID NOT NULL,
    source_sim_id TEXT NOT NULL,
    about_sim_id TEXT NOT NULL,
    target_sim_id TEXT NOT NULL,
    fact TEXT NOT NULL,
    secret_level SMALLINT NOT NULL DEFAULT 1 CHECK (secret_level BETWEEN 0 AND 2),
    deliver_after_minute BIGINT NOT NULL DEFAULT 0,
    delivered BOOLEAN NOT NULL DEFAULT false,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_tw_gossip_pending
    ON townwhisper_gossip_queue (branch_id, target_sim_id, delivered, deliver_after_minute);

CREATE TABLE IF NOT EXISTS townwhisper_lot_notes (
    branch_id UUID NOT NULL,
    lot_name TEXT NOT NULL,
    atmosphere TEXT NOT NULL DEFAULT '',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (branch_id, lot_name)
);

CREATE TABLE IF NOT EXISTS townwhisper_runtime_config (
    config_key TEXT PRIMARY KEY,
    payload JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
