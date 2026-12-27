-- Coach Tia Fitness — core schema (PostgreSQL)
--
-- Ported from the original SQLite schema. Two choices worth knowing about:
--
--  * Boolean-ish columns stay INTEGER (0/1) rather than becoming BOOLEAN, so
--    every existing query and template that tests `active = 1` or reads
--    `is_redeemed` keeps working unchanged.
--  * Timestamps stay TEXT in UTC ('YYYY-MM-DD HH:MM:SS'), the exact format
--    SQLite's datetime('now') produced, so stored values and anything that
--    parses or displays them behave identically.

CREATE TABLE IF NOT EXISTS users (
    id              SERIAL PRIMARY KEY,
    email           TEXT NOT NULL UNIQUE,
    password_hash   TEXT NOT NULL,
    password_salt   TEXT NOT NULL,
    name            TEXT NOT NULL,
    role            TEXT NOT NULL DEFAULT 'member' CHECK (role IN ('member', 'admin')),
    created_at      TEXT NOT NULL DEFAULT to_char(now() AT TIME ZONE 'utc', 'YYYY-MM-DD HH24:MI:SS')
);

-- The catalog of purchasable/ownable products. FitBox, Resistance Bar,
-- Glute Growth, Glute Growth Academy, Coach Tia+, Virtual Coaching,
-- Train with Tia all live here as rows, not hardcoded pages.
CREATE TABLE IF NOT EXISTS programs (
    id              SERIAL PRIMARY KEY,
    slug            TEXT NOT NULL UNIQUE,
    name            TEXT NOT NULL,
    category        TEXT NOT NULL, -- fitbox | resistance_bar | glute_growth | glute_growth_academy | coach_tia_plus | virtual_coaching | train_with_tia
    tagline         TEXT,
    description     TEXT,
    is_sequential   INTEGER NOT NULL DEFAULT 1, -- 1 = workouts unlock in order
    is_membership   INTEGER NOT NULL DEFAULT 0, -- 1 = recurring access (e.g. Coach Tia+)
    price_cents     INTEGER,
    active          INTEGER NOT NULL DEFAULT 1,
    created_at      TEXT NOT NULL DEFAULT to_char(now() AT TIME ZONE 'utc', 'YYYY-MM-DD HH24:MI:SS')
);

CREATE TABLE IF NOT EXISTS workouts (
    id              SERIAL PRIMARY KEY,
    program_id      INTEGER NOT NULL REFERENCES programs(id) ON DELETE CASCADE,
    order_index     INTEGER NOT NULL,
    title           TEXT NOT NULL,
    description     TEXT,
    video_url       TEXT,
    duration_minutes INTEGER,
    created_at      TEXT NOT NULL DEFAULT to_char(now() AT TIME ZONE 'utc', 'YYYY-MM-DD HH24:MI:SS'),
    UNIQUE(program_id, order_index)
);

-- Reusable exercise library, independent of any one workout, per the
-- "reusable exercise library" requirement in the brief.
CREATE TABLE IF NOT EXISTS exercises (
    id              SERIAL PRIMARY KEY,
    name            TEXT NOT NULL,
    description     TEXT,
    video_url       TEXT,
    created_at      TEXT NOT NULL DEFAULT to_char(now() AT TIME ZONE 'utc', 'YYYY-MM-DD HH24:MI:SS')
);

CREATE TABLE IF NOT EXISTS workout_exercises (
    id              SERIAL PRIMARY KEY,
    workout_id      INTEGER NOT NULL REFERENCES workouts(id) ON DELETE CASCADE,
    exercise_id     INTEGER NOT NULL REFERENCES exercises(id) ON DELETE CASCADE,
    order_index     INTEGER NOT NULL DEFAULT 0,
    sets            INTEGER,
    reps            TEXT, -- text so it can hold "12" or "30 sec" or "AMRAP"
    notes           TEXT
);

-- Who owns access to what. A user can own multiple programs at once; the
-- member dashboard is a query over this table, never hardcoded per-user.
CREATE TABLE IF NOT EXISTS product_access (
    id              SERIAL PRIMARY KEY,
    user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    program_id      INTEGER NOT NULL REFERENCES programs(id) ON DELETE CASCADE,
    source          TEXT NOT NULL DEFAULT 'admin_grant', -- activation_code | purchase | admin_grant
    granted_at      TEXT NOT NULL DEFAULT to_char(now() AT TIME ZONE 'utc', 'YYYY-MM-DD HH24:MI:SS'),
    expires_at      TEXT, -- null = lifetime/no expiry; used for memberships later
    UNIQUE(user_id, program_id)
);

-- FitBox / Resistance Bar physical-product activation codes.
CREATE TABLE IF NOT EXISTS activation_codes (
    id              SERIAL PRIMARY KEY,
    code            TEXT NOT NULL UNIQUE,
    program_id      INTEGER NOT NULL REFERENCES programs(id) ON DELETE CASCADE,
    is_redeemed     INTEGER NOT NULL DEFAULT 0,
    redeemed_by     INTEGER REFERENCES users(id) ON DELETE SET NULL,
    redeemed_at     TEXT,
    batch_note      TEXT, -- e.g. "Sept 2026 print run"
    created_at      TEXT NOT NULL DEFAULT to_char(now() AT TIME ZONE 'utc', 'YYYY-MM-DD HH24:MI:SS')
);

-- Per-workout completion, which is what progress %, streaks and sequential
-- unlocking are all computed from.
CREATE TABLE IF NOT EXISTS workout_completions (
    id              SERIAL PRIMARY KEY,
    user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    workout_id      INTEGER NOT NULL REFERENCES workouts(id) ON DELETE CASCADE,
    completed_at    TEXT NOT NULL DEFAULT to_char(now() AT TIME ZONE 'utc', 'YYYY-MM-DD HH24:MI:SS'),
    UNIQUE(user_id, workout_id)
);

CREATE INDEX IF NOT EXISTS idx_workouts_program ON workouts(program_id, order_index);
CREATE INDEX IF NOT EXISTS idx_product_access_user ON product_access(user_id);
CREATE INDEX IF NOT EXISTS idx_completions_user ON workout_completions(user_id);

-- Top-of-funnel email capture. A lead is not a user account — it's the
-- record of someone who opted in for a free lead magnet before ever
-- creating a login. GHL webhook calls fire from wherever a lead row is
-- inserted or updated (see app/blueprints/public/routes.py).
CREATE TABLE IF NOT EXISTS leads (
    id              SERIAL PRIMARY KEY,
    email           TEXT NOT NULL UNIQUE,
    name            TEXT,
    source          TEXT NOT NULL DEFAULT 'kickstart', -- kickstart | tripwire | other
    converted_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at      TEXT NOT NULL DEFAULT to_char(now() AT TIME ZONE 'utc', 'YYYY-MM-DD HH24:MI:SS')
);

CREATE INDEX IF NOT EXISTS idx_leads_email ON leads(email);

-- High-ticket programs (Train With Tia, Virtual Coaching) don't self-checkout
-- — signing up captures a questionnaire and auto-books a consultation slot
-- instead. Tia closes the actual sale on the call; this table is her
-- calendar + the lead context she needs going into it.
CREATE TABLE IF NOT EXISTS consultations (
    id              SERIAL PRIMARY KEY,
    user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    program_id      INTEGER NOT NULL REFERENCES programs(id) ON DELETE CASCADE,
    phone           TEXT,
    goal            TEXT,
    experience_level TEXT,
    scheduled_at    TEXT NOT NULL, -- ISO datetime of the booked slot
    status          TEXT NOT NULL DEFAULT 'scheduled', -- scheduled | completed | canceled
    created_at      TEXT NOT NULL DEFAULT to_char(now() AT TIME ZONE 'utc', 'YYYY-MM-DD HH24:MI:SS')
);

CREATE INDEX IF NOT EXISTS idx_consultations_scheduled ON consultations(scheduled_at);

-- ---------------------------------------------------------------------------
-- Workout player (added with the set-by-set player)
--
-- Written as idempotent ALTERs rather than edits to the CREATE TABLEs above,
-- so an existing database picks them up on the next boot without a separate
-- migration step and without touching data already in it.
-- ---------------------------------------------------------------------------

-- Coaching detail the player shows alongside each exercise.
ALTER TABLE exercises ADD COLUMN IF NOT EXISTS cue           TEXT;
ALTER TABLE exercises ADD COLUMN IF NOT EXISTS muscle_group  TEXT;
ALTER TABLE exercises ADD COLUMN IF NOT EXISTS equipment     TEXT;
ALTER TABLE exercises ADD COLUMN IF NOT EXISTS demo_seconds  INTEGER;

-- Rest is a property of the exercise's slot in a workout, not of the exercise:
-- the same hip thrust rests 90s as a main lift and 45s as a warm-up.
ALTER TABLE workout_exercises ADD COLUMN IF NOT EXISTS rest_seconds   INTEGER;
-- Starting load shown in the weight field before the member has ever logged one.
ALTER TABLE workout_exercises ADD COLUMN IF NOT EXISTS target_weight  TEXT;
-- 1 = the number in the big counter is seconds, not reps (finishers, planks).
ALTER TABLE workout_exercises ADD COLUMN IF NOT EXISTS is_timed       INTEGER NOT NULL DEFAULT 0;

-- How the session went, captured on the finish screen.
ALTER TABLE workout_completions ADD COLUMN IF NOT EXISTS duration_seconds INTEGER;
ALTER TABLE workout_completions ADD COLUMN IF NOT EXISTS feel             TEXT;
ALTER TABLE workout_completions ADD COLUMN IF NOT EXISTS note             TEXT;

-- What was actually lifted, set by set. Kept separate from completions so a
-- workout can be finished with no logging at all, and so the player can offer
-- "what you did last time" without re-reading the whole history.
CREATE TABLE IF NOT EXISTS exercise_results (
    id                  SERIAL PRIMARY KEY,
    user_id             INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    workout_exercise_id INTEGER NOT NULL REFERENCES workout_exercises(id) ON DELETE CASCADE,
    set_index           INTEGER NOT NULL,   -- 1-based
    weight              TEXT,               -- text: holds "95", "bodyweight", "red band"
    reps                TEXT,
    logged_at           TEXT NOT NULL DEFAULT to_char(now() AT TIME ZONE 'utc', 'YYYY-MM-DD HH24:MI:SS')
);

CREATE INDEX IF NOT EXISTS idx_results_user_we ON exercise_results(user_id, workout_exercise_id, set_index);
