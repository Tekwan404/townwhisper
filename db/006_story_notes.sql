CREATE TABLE IF NOT EXISTS townwhisper_story_notes (
    branch_id uuid NOT NULL,
    subject text NOT NULL CHECK (subject = 'world' OR subject ~ '^[0-9]{1,20}$'),
    speech_traits text NOT NULL DEFAULT '' CHECK (char_length(speech_traits) <= 240),
    background text NOT NULL DEFAULT '' CHECK (char_length(background) <= 800),
    world_notes text NOT NULL DEFAULT '' CHECK (char_length(world_notes) <= 1000),
    PRIMARY KEY (branch_id, subject),
    CHECK ((subject = 'world' AND speech_traits = '' AND background = '') OR
           (subject <> 'world' AND world_notes = ''))
);
