CREATE TABLE IF NOT EXISTS phase0_turn (
    operation_id uuid PRIMARY KEY,
    request jsonb NOT NULL,
    response jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
