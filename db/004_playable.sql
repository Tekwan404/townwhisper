CREATE TABLE IF NOT EXISTS townwhisper_forgotten_operation (
    operation_id uuid PRIMARY KEY,
    erased_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

CREATE INDEX IF NOT EXISTS townwhisper_pair_memory_idx ON phase0_turn (
    (request->>'branch_id'), (request->>'actor_sim_id'), (request->>'sim_id'), created_at DESC
) WHERE response->>'memory' IS NOT NULL;
