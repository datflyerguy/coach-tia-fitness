"""Seeds the reusable exercise library and builds real workouts out of it.

Before this, every workout in the catalog was an empty shell: a title and a
"mark complete" button with no exercises behind it. The player needs actual
sets, reps, rest and coaching cues to run.

Exercises are reusable records (the brief is explicit about this): the same
Glute Bridge row is referenced by the Kickstart, FitBox and Glute Growth
programs rather than being duplicated per program. Sets, reps, rest and
starting load belong to the exercise's slot in a workout, not to the exercise.

Safe to run repeatedly: exercises are matched on name, and a workout that
already has exercises attached is left alone.
"""
from app.db import get_db

# name, cue, muscle group, equipment, demo length
EXERCISES = [
    ("Glute Bridge", "Heels close to your glutes, ribs down. Squeeze at the top and hold for a full second before lowering.", "Glutes", "Bodyweight", 42),
    ("Barbell Hip Thrust", "Chin tucked, ribs down. Drive through your heels and squeeze at the top — don't arch your back to get higher.", "Glutes", "Barbell", 58),
    ("Romanian Deadlift", "Soft knees, long spine. Push your hips back and feel the stretch in your hamstrings, not your lower back.", "Hamstrings", "Barbell", 55),
    ("Bulgarian Split Squat", "Front foot flat, back foot light. Keep your weight in the front leg. Each leg is its own set.", "Quads / Glutes", "Dumbbells", 50),
    ("Cable Kickback", "Hinge slightly forward and brace your core. Lead with the heel and pause at the top.", "Glutes", "Cable", 38),
    ("Frog Pump", "Heels together, knees wide and open. Fast pumps, constant tension — go until it burns, then give ten more.", "Glutes", "Bodyweight", 33),
    ("Goblet Squat", "Hold the weight at your chest, elbows inside your knees. Sit down between your hips, not back.", "Quads / Glutes", "Dumbbell", 45),
    ("Dumbbell Row", "Flat back, shoulder down away from your ear. Pull to your hip, not your armpit.", "Back", "Dumbbells", 40),
    ("Push-Up", "Hands under your shoulders, body in one line. Drop to your knees the moment your hips sag.", "Chest / Triceps", "Bodyweight", 36),
    ("Walking Lunge", "Step long, drop straight down. Front knee tracks over your middle toe.", "Quads / Glutes", "Bodyweight", 44),
    ("Plank", "Elbows under shoulders, glutes squeezed. Stop when your hips drop — quality over clock.", "Core", "Bodyweight", 30),
    ("Dead Bug", "Lower back pressed into the floor the whole time. Slow and opposite — right arm, left leg.", "Core", "Bodyweight", 35),
    ("Banded Lateral Walk", "Band above the knees, athletic stance. Small steps, keep tension — don't let your feet click together.", "Glute Medius", "Band", 32),
    ("Hip Flexor Stretch", "Tuck your pelvis under before you lean. You should feel it at the front of the back hip.", "Mobility", "Bodyweight", 40),
    ("Cat-Cow", "Move one vertebra at a time. Breathe out as you round, in as you arch.", "Mobility", "Bodyweight", 38),
    ("Jump Squat", "Land quietly through your whole foot. Soft knees, immediately into the next rep.", "Legs / Conditioning", "Bodyweight", 30),
    ("Mountain Climber", "Hips level, no bouncing. Drive the knee to your chest and back without dropping your shoulders.", "Core / Conditioning", "Bodyweight", 28),
    ("Glute Bridge March", "Hold the bridge up the whole time. Lift one knee without letting that hip drop.", "Glutes / Core", "Bodyweight", 36),
]

# workout title -> [(exercise, sets, reps, rest, target weight, timed)]
WORKOUTS = {
    "Day 1 — Warm-Up & Movement Foundations": [
        ("Cat-Cow", 1, "60", 30, "", 1),
        ("Hip Flexor Stretch", 2, "45", 20, "", 1),
        ("Glute Bridge", 3, "15", 45, "", 0),
        ("Dead Bug", 3, "10", 45, "", 0),
        ("Plank", 3, "30", 45, "", 1),
    ],
    "Day 2 — Full-Body Strength Basics": [
        ("Glute Bridge", 2, "15", 30, "", 0),
        ("Goblet Squat", 3, "12", 75, "20", 0),
        ("Dumbbell Row", 3, "12", 60, "15", 0),
        ("Push-Up", 3, "8", 60, "", 0),
        ("Walking Lunge", 2, "20", 60, "", 0),
    ],
    "Day 3 — Core & Conditioning": [
        ("Banded Lateral Walk", 2, "20", 30, "", 0),
        ("Jump Squat", 4, "12", 45, "", 0),
        ("Mountain Climber", 4, "40", 45, "", 1),
        ("Dead Bug", 3, "12", 40, "", 0),
        ("Plank", 3, "45", 45, "", 1),
    ],
    "Day 4 — Mobility & Recovery": [
        ("Cat-Cow", 2, "60", 30, "", 1),
        ("Hip Flexor Stretch", 2, "60", 30, "", 1),
        ("Glute Bridge", 2, "15", 40, "", 0),
        ("Dead Bug", 2, "10", 40, "", 0),
    ],
    "Day 5 — Putting It Together": [
        ("Glute Bridge", 2, "15", 30, "", 0),
        ("Goblet Squat", 3, "12", 75, "20", 0),
        ("Walking Lunge", 3, "20", 60, "", 0),
        ("Dumbbell Row", 3, "12", 60, "15", 0),
        ("Frog Pump", 1, "45", 0, "", 1),
    ],
}

# FitBox workouts 01-20 cycle through four templates. The box ships with
# dumbbells and a band, so everything here is doable with those.
FITBOX_TEMPLATES = [
    ("Lower Body — Glute Focus", [
        ("Glute Bridge", 2, "15", 30, "", 0),
        ("Goblet Squat", 4, "12", 75, "20", 0),
        ("Bulgarian Split Squat", 3, "10", 60, "15", 0),
        ("Cable Kickback", 3, "12", 45, "", 0),
        ("Frog Pump", 1, "45", 0, "", 1),
    ]),
    ("Upper Body & Core", [
        ("Cat-Cow", 1, "45", 20, "", 1),
        ("Push-Up", 4, "8", 60, "", 0),
        ("Dumbbell Row", 4, "12", 60, "15", 0),
        ("Dead Bug", 3, "12", 40, "", 0),
        ("Plank", 3, "40", 45, "", 1),
    ]),
    ("Full Body Strength", [
        ("Banded Lateral Walk", 2, "20", 30, "", 0),
        ("Goblet Squat", 3, "12", 75, "25", 0),
        ("Romanian Deadlift", 3, "10", 75, "30", 0),
        ("Dumbbell Row", 3, "12", 60, "15", 0),
        ("Walking Lunge", 2, "20", 60, "", 0),
    ]),
    ("Conditioning Burn", [
        ("Glute Bridge March", 2, "20", 30, "", 0),
        ("Jump Squat", 4, "15", 45, "", 0),
        ("Mountain Climber", 4, "45", 45, "", 1),
        ("Walking Lunge", 3, "20", 45, "", 0),
        ("Plank", 2, "45", 40, "", 1),
    ]),
]


def _exercise_ids(db):
    ids = {}
    for name, cue, muscle, equip, demo in EXERCISES:
        row = db.execute("SELECT id FROM exercises WHERE name = ?", (name,)).fetchone()
        if row:
            ids[name] = row["id"]
            db.execute(
                "UPDATE exercises SET cue = ?, muscle_group = ?, equipment = ?, demo_seconds = ? WHERE id = ?",
                (cue, muscle, equip, demo, row["id"]),
            )
        else:
            ids[name] = db.insert_id(
                """INSERT INTO exercises (name, description, cue, muscle_group, equipment, demo_seconds)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (name, cue, cue, muscle, equip, demo),
            )
    db.commit()
    return ids


def _attach(db, ids, workout_id, rows):
    has = db.execute(
        "SELECT COUNT(*) AS c FROM workout_exercises WHERE workout_id = ?", (workout_id,)
    ).fetchone()["c"]
    if has:
        return 0
    for i, (name, sets, reps, rest, weight, timed) in enumerate(rows, start=1):
        db.execute(
            """INSERT INTO workout_exercises
               (workout_id, exercise_id, order_index, sets, reps, rest_seconds, target_weight, is_timed)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (workout_id, ids[name], i, sets, reps, rest, weight, timed),
        )
    db.commit()
    return len(rows)


def run():
    db = get_db()
    ids = _exercise_ids(db)
    print(f"exercise library: {len(ids)} exercises")

    attached = 0
    for title, rows in WORKOUTS.items():
        w = db.execute("SELECT id FROM workouts WHERE title = ?", (title,)).fetchone()
        if w:
            n = _attach(db, ids, w["id"], rows)
            attached += n
            if n:
                print(f"  {title}: {n} exercises")

    fitbox = db.execute("SELECT id FROM programs WHERE slug = 'fitbox'").fetchone()
    if fitbox:
        workouts = db.execute(
            "SELECT id, order_index, title FROM workouts WHERE program_id = ? ORDER BY order_index",
            (fitbox["id"],),
        ).fetchall()
        for w in workouts:
            label, rows = FITBOX_TEMPLATES[(w["order_index"] - 1) % len(FITBOX_TEMPLATES)]
            n = _attach(db, ids, w["id"], rows)
            attached += n
            if n:
                # Give the numbered FitBox workouts a real name while we're here.
                db.execute(
                    "UPDATE workouts SET title = ?, description = ? WHERE id = ?",
                    (f"{w['order_index']:02d} · {label}",
                     "FitBox session — dumbbells and band.", w["id"]),
                )
        db.commit()
        print(f"  FitBox: {len(workouts)} workouts built from {len(FITBOX_TEMPLATES)} templates")

    print(f"attached {attached} exercise slots")


if __name__ == "__main__":
    from app import create_app
    app = create_app()
    with app.app_context():
        run()
