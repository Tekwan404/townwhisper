ALTER TABLE townwhisper_sim_profile
    ADD COLUMN IF NOT EXISTS clothing TEXT NOT NULL DEFAULT '';

ALTER TABLE townwhisper_memory_v2
    ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMPTZ;

CREATE INDEX IF NOT EXISTS idx_tw_mem_v2_active
    ON townwhisper_memory_v2 (branch_id, sim_id, actor_sim_id, created_at DESC)
    WHERE deleted_at IS NULL;

ALTER TABLE townwhisper_coop_players
    ADD COLUMN IF NOT EXISTS member_token TEXT NOT NULL DEFAULT '';

ALTER TABLE phase0_turn
    DROP CONSTRAINT IF EXISTS phase0_turn_action_outcome_check;

ALTER TABLE phase0_turn
    ADD CONSTRAINT phase0_turn_action_outcome_check
    CHECK (action_outcome IN ('queued', 'started', 'rejected', 'fulfilled', 'unfulfilled'));
