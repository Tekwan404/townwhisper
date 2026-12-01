CREATE INDEX IF NOT EXISTS phase0_turn_branch_pair_date_idx
    ON phase0_turn ((request->>'branch_id'), (request->>'actor_sim_id'), (request->>'sim_id'),
                    created_at DESC, operation_id DESC)
    WHERE (request->>'branch_id') IS NOT NULL;
