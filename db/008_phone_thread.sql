ALTER TABLE townwhisper_promise ADD COLUMN IF NOT EXISTS delivered_at timestamptz;

CREATE INDEX IF NOT EXISTS townwhisper_phone_turn_idx ON phase0_turn (
    (request->>'branch_id'), (request->>'actor_sim_id'), (request->>'sim_id'), created_at DESC
) WHERE request->>'channel' = 'phone';
