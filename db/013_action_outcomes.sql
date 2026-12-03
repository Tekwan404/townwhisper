ALTER TABLE phase0_turn ADD COLUMN IF NOT EXISTS action_outcome text CHECK (action_outcome IN ('queued', 'rejected'));
