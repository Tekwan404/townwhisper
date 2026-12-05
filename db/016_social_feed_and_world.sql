-- TownWhisper v2.5: TownFeed Social Network (SulSul-style) & Relationship Milestones
-- Safe, idempotent migration (PostgreSQL 17+)

CREATE TABLE IF NOT EXISTS townwhisper_social_posts (
    post_id UUID PRIMARY KEY,
    branch_id UUID NOT NULL,
    author_sim_id TEXT NOT NULL,
    author_name TEXT NOT NULL,
    author_mood TEXT NOT NULL DEFAULT 'fine',
    body TEXT NOT NULL,
    location TEXT NOT NULL DEFAULT '',
    tagged_sims TEXT[] NOT NULL DEFAULT ARRAY[]::text[],
    is_player BOOLEAN NOT NULL DEFAULT false,
    is_drama BOOLEAN NOT NULL DEFAULT false,
    likes_count INT NOT NULL DEFAULT 0,
    liked_by_player BOOLEAN NOT NULL DEFAULT false,
    game_minute BIGINT NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_tw_social_posts_branch
    ON townwhisper_social_posts (branch_id, created_at DESC);

CREATE TABLE IF NOT EXISTS townwhisper_social_comments (
    comment_id UUID PRIMARY KEY,
    post_id UUID NOT NULL REFERENCES townwhisper_social_posts(post_id) ON DELETE CASCADE,
    author_sim_id TEXT NOT NULL,
    author_name TEXT NOT NULL,
    author_mood TEXT NOT NULL DEFAULT 'fine',
    body TEXT NOT NULL,
    is_player BOOLEAN NOT NULL DEFAULT false,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_tw_social_comments_post
    ON townwhisper_social_comments (post_id, created_at ASC);

CREATE TABLE IF NOT EXISTS townwhisper_milestones (
    branch_id UUID NOT NULL,
    actor_sim_id TEXT NOT NULL,
    sim_id TEXT NOT NULL,
    milestone_key TEXT NOT NULL,
    unlocked_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (branch_id, actor_sim_id, sim_id, milestone_key)
);
