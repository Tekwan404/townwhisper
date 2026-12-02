CREATE TABLE IF NOT EXISTS townwhisper_phone_seen (
    branch_id uuid NOT NULL,
    actor_sim_id text NOT NULL,
    sim_id text NOT NULL,
    operation_id uuid NOT NULL,
    PRIMARY KEY (branch_id, actor_sim_id, sim_id)
);
