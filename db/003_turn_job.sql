CREATE TABLE IF NOT EXISTS townwhisper_turn_job (
    operation_id uuid PRIMARY KEY,
    request jsonb NOT NULL,
    status text NOT NULL CHECK (status IN ('pending', 'done', 'failed')),
    updated_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
