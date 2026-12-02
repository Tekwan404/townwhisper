CREATE TABLE IF NOT EXISTS townwhisper_promise (
    operation_id uuid PRIMARY KEY REFERENCES phase0_turn(operation_id) ON DELETE CASCADE,
    branch_id uuid NOT NULL,
    actor_sim_id text NOT NULL,
    sim_id text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('visit', 'phone_message')),
    subject text NOT NULL CHECK (char_length(subject) BETWEEN 1 AND 160),
    due_minute bigint NOT NULL CHECK (due_minute >= 0),
    claim_minute bigint,
    status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'claimed', 'fulfilled', 'unfulfilled')),
    message text CHECK (char_length(message) <= 400)
);

CREATE INDEX IF NOT EXISTS townwhisper_promise_schedule_idx
    ON townwhisper_promise (branch_id, actor_sim_id, due_minute)
    WHERE status IN ('pending', 'claimed');
