CREATE TABLE IF NOT EXISTS townwhisper_autonomy_call (
    operation_id uuid PRIMARY KEY,
    started_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

CREATE INDEX IF NOT EXISTS townwhisper_autonomy_started_idx ON townwhisper_autonomy_call (started_at);
