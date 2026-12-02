ALTER TABLE townwhisper_promise DROP CONSTRAINT IF EXISTS townwhisper_promise_status_check;
ALTER TABLE townwhisper_promise ADD CONSTRAINT townwhisper_promise_status_check
    CHECK (status IN ('pending', 'claimed', 'fulfilled', 'unfulfilled', 'handed_off'));
