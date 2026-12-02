ALTER TABLE townwhisper_promise ADD COLUMN IF NOT EXISTS place text CHECK (place IN ('home', 'current_lot'));
ALTER TABLE townwhisper_promise DROP CONSTRAINT IF EXISTS townwhisper_promise_kind_check;
ALTER TABLE townwhisper_promise ADD CONSTRAINT townwhisper_promise_kind_check
    CHECK (kind IN ('visit', 'date', 'phone_message'));
