"""Everything the set-by-set workout player needs.

The player runs the whole session in the browser and posts once at the end,
rather than calling the server after every set. A member mid-workout may be in
a gym basement with no signal, and twenty round trips is twenty chances to lose
their session; one save at the end is one.
"""
import json


def get_player_plan(db, workout_id, user_id):
    """The exercises of a workout, in order, with everything the player shows:
    cue, sets, reps, rest, whether the counter is seconds, and the weight to
    pre-fill — the member's own last logged weight where there is one, falling
    back to the slot's target."""
    rows = db.execute(
        """
        SELECT we.id AS we_id, we.order_index, we.sets, we.reps, we.rest_seconds,
               we.target_weight, we.is_timed,
               e.name, e.cue, e.description, e.muscle_group, e.equipment, e.demo_seconds
        FROM workout_exercises we
        JOIN exercises e ON e.id = we.exercise_id
        WHERE we.workout_id = ?
        ORDER BY we.order_index
        """,
        (workout_id,),
    ).fetchall()

    last = {}
    if rows and user_id:
        ids = tuple(r["we_id"] for r in rows)
        placeholders = ",".join(["?"] * len(ids))
        for r in db.execute(
            f"""
            SELECT DISTINCT ON (workout_exercise_id) workout_exercise_id, weight
            FROM exercise_results
            WHERE user_id = ? AND workout_exercise_id IN ({placeholders})
            ORDER BY workout_exercise_id, logged_at DESC, id DESC
            """,
            (user_id, *ids),
        ).fetchall():
            if r["weight"]:
                last[r["workout_exercise_id"]] = r["weight"]

    plan = []
    for r in rows:
        plan.append({
            "we_id": r["we_id"],
            "name": r["name"],
            "cue": r["cue"] or r["description"] or "",
            "muscle": r["muscle_group"] or "",
            "equipment": r["equipment"] or "",
            "demo": r["demo_seconds"] or 0,
            "sets": r["sets"] or 1,
            "reps": r["reps"] or "",
            "rest": r["rest_seconds"] if r["rest_seconds"] is not None else 60,
            "timed": bool(r["is_timed"]),
            "weight": last.get(r["we_id"]) or (r["target_weight"] or ""),
        })
    return plan


def plan_totals(plan):
    sets = sum(p["sets"] for p in plan)
    # A rough minutes estimate: work time plus the rest actually programmed.
    seconds = sum(p["sets"] * (40 + p["rest"]) for p in plan)
    return {"exercises": len(plan), "sets": sets, "minutes": max(1, round(seconds / 60))}


def save_session(db, user_id, workout_id, duration_seconds=None, feel=None, note=None, sets=None):
    """Records the completion and whatever was logged along the way.

    Completion is upserted, so finishing a workout twice updates the record
    rather than failing on the unique constraint or creating a duplicate.
    """
    feel = (feel or "").strip()[:40] or None
    note = (note or "").strip()[:2000] or None
    try:
        duration_seconds = int(duration_seconds) if duration_seconds else None
    except (TypeError, ValueError):
        duration_seconds = None
    if duration_seconds is not None and not (0 < duration_seconds < 60 * 60 * 8):
        duration_seconds = None

    db.execute(
        """
        INSERT INTO workout_completions (user_id, workout_id, duration_seconds, feel, note)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT (user_id, workout_id) DO UPDATE
          SET duration_seconds = COALESCE(EXCLUDED.duration_seconds, workout_completions.duration_seconds),
              feel             = COALESCE(EXCLUDED.feel, workout_completions.feel),
              note             = COALESCE(EXCLUDED.note, workout_completions.note)
        """,
        (user_id, workout_id, duration_seconds, feel, note),
    )

    valid = {
        r["id"]
        for r in db.execute(
            "SELECT id FROM workout_exercises WHERE workout_id = ?", (workout_id,)
        ).fetchall()
    }
    saved = 0
    for s in (sets or [])[:200]:
        try:
            we_id = int(s.get("we_id"))
            idx = int(s.get("set"))
        except (TypeError, ValueError, AttributeError):
            continue
        # Only accept slots that belong to this workout — the ids come from the
        # browser, so they are not trusted on their face.
        if we_id not in valid or not (0 < idx <= 100):
            continue
        weight = (str(s.get("weight") or "")).strip()[:24] or None
        reps = (str(s.get("reps") or "")).strip()[:24] or None
        if not weight and not reps:
            continue
        db.execute(
            """INSERT INTO exercise_results (user_id, workout_exercise_id, set_index, weight, reps)
               VALUES (?, ?, ?, ?, ?)""",
            (user_id, we_id, idx, weight, reps),
        )
        saved += 1
    db.commit()
    return saved
