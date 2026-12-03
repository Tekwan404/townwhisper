ALTER TABLE townwhisper_phone_seen ADD COLUMN IF NOT EXISTS position smallint NOT NULL DEFAULT 1;

ALTER TABLE townwhisper_promise ADD COLUMN IF NOT EXISTS receipt_result text;
ALTER TABLE townwhisper_promise ADD COLUMN IF NOT EXISTS receipt_reason text;
