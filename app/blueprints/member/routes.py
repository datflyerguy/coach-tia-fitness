import json

from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify

from ...db import get_db
from ...auth import login_required, current_user
from ...models.programs import get_program_by_slug, get_workouts_for_program, get_exercises_for_workout
from ...models.access import (
    get_user_programs,
    user_has_access,
    redeem_activation_code,
    get_completed_workout_ids,
    mark_workout_complete,
    get_current_streak,
)
from ...ghl import send_event
from ...models.consultations import get_upcoming_for_user
from ...models.player import get_player_plan, plan_totals, save_session

member_bp = Blueprint("member", __name__)


@member_bp.route("/")
@login_required
def dashboard():
    db = get_db()
    user = current_user()
    programs = get_user_programs(db, user["id"])
    streak = get_current_streak(db, user["id"])
    upcoming_consultations = get_upcoming_for_user(db, user["id"])
    return render_template(
        "member/dashboard.html", programs=programs, streak=streak,
        upcoming_consultations=upcoming_consultations,
    )


@member_bp.route("/activate", methods=["GET", "POST"])
def activate():
    """FitBox / Resistance Bar QR activation. Reachable logged-out (per the
    brief's flow: scan QR -> log in or create account -> enter code), so it
    redirects through login/signup with ?next= back here if needed."""
    user = current_user()
    result = None
    if request.method == "POST":
        if not user:
            return redirect(url_for("public.login", next=url_for("member.activate")))
        db = get_db()
        code = request.form.get("code", "")
        result = redeem_activation_code(db, code, user["id"])
    return render_template("member/activate.html", result=result, user=user)


@member_bp.route("/programs/<slug>")
@login_required
def program_player(slug):
    db = get_db()
    user = current_user()
    program = get_program_by_slug(db, slug)
    if program is None or not user_has_access(db, user["id"], program["id"]):
        return render_template("member/no_access.html", slug=slug), 403

    workouts = get_workouts_for_program(db, program["id"])
    completed_ids = get_completed_workout_ids(db, user["id"], program["id"])

    # In a sequential program a workout is open once everything before it is
    # done, which always leaves exactly one new workout available (and the
    # first one open on day one). The previous version only ever unlocked a
    # workout that was ALREADY complete, so the first workout of every
    # sequential program was locked and no one could start one at all.
    sequential = bool(program["is_sequential"])
    blocked = False
    workout_rows = []
    for w in workouts:
        is_done = w["id"] in completed_ids
        is_unlocked = True if not sequential else not blocked
        workout_rows.append({"workout": w, "done": is_done, "unlocked": is_unlocked})
        if sequential and not is_done:
            blocked = True

    total = len(workouts)
    done_count = len(completed_ids)
    percent = round((done_count / total) * 100) if total else 0

    return render_template(
        "member/program_player.html",
        program=program,
        workout_rows=workout_rows,
        percent=percent,
        done_count=done_count,
        total=total,
    )


@member_bp.route("/workouts/<int:workout_id>/detail")
@login_required
def workout_detail(workout_id):
    db = get_db()
    user = current_user()
    from ...models.programs import get_workout_by_id

    workout = get_workout_by_id(db, workout_id)
    if workout is None:
        return render_template("member/no_access.html", slug=""), 404
    from ...models.programs import get_program_by_id

    program = get_program_by_id(db, workout["program_id"])
    if not user_has_access(db, user["id"], program["id"]):
        return render_template("member/no_access.html", slug=program["slug"]), 403

    exercises = get_exercises_for_workout(db, workout_id)
    completed_ids = get_completed_workout_ids(db, user["id"], program["id"])
    is_done = workout_id in completed_ids
    return render_template(
        "member/workout_detail.html", workout=workout, program=program, exercises=exercises, is_done=is_done
    )


def _complete_and_notify(db, user, workout_id):
    """Marks the workout done and fires the 50%/100% program events exactly
    once, on the workout that actually crossed the threshold. Returns the
    program row (or None)."""
    from ...models.programs import get_workout_by_id, get_program_by_id

    workout = get_workout_by_id(db, workout_id)
    program = get_program_by_id(db, workout["program_id"]) if workout else None

    before_pct = None
    if program:
        total = len(get_workouts_for_program(db, program["id"]))
        done_before = len(get_completed_workout_ids(db, user["id"], program["id"]))
        before_pct = round((done_before / total) * 100) if total else 0

    mark_workout_complete(db, user["id"], workout_id)

    if program and before_pct is not None:
        total = len(get_workouts_for_program(db, program["id"]))
        done_after = len(get_completed_workout_ids(db, user["id"], program["id"]))
        after_pct = round((done_after / total) * 100) if total else 0
        if before_pct < 50 <= after_pct:
            send_event("program_50_percent", user["email"], user["name"], program=program["slug"])
        if before_pct < 100 <= after_pct:
            send_event("program_100_percent", user["email"], user["name"], program=program["slug"])
    return program


def _workout_and_program(db, user, workout_id):
    """Loads a workout plus its program, enforcing that the member owns it.
    Returns (workout, program, error_response)."""
    from ...models.programs import get_workout_by_id, get_program_by_id

    workout = get_workout_by_id(db, workout_id)
    if workout is None:
        return None, None, (render_template("member/no_access.html", slug=""), 404)
    program = get_program_by_id(db, workout["program_id"])
    if not program or not user_has_access(db, user["id"], program["id"]):
        slug = program["slug"] if program else ""
        return None, None, (render_template("member/no_access.html", slug=slug), 403)
    return workout, program, None


@member_bp.route("/workouts/<int:workout_id>/complete", methods=["POST"])
@login_required
def complete_workout(workout_id):
    db = get_db()
    user = current_user()
    program = _complete_and_notify(db, user, workout_id)
    if program:
        return redirect(url_for("member.program_player", slug=program["slug"]))
    return redirect(url_for("member.dashboard"))


@member_bp.route("/workouts/<int:workout_id>/play")
@login_required
def play(workout_id):
    """The set-by-set workout player."""
    db = get_db()
    user = current_user()
    workout, program, err = _workout_and_program(db, user, workout_id)
    if err:
        return err

    plan = get_player_plan(db, workout_id, user["id"])
    if not plan:
        # No exercises attached yet — the simple page can still mark it done.
        return redirect(url_for("member.workout_detail", workout_id=workout_id))

    done_ids = get_completed_workout_ids(db, user["id"], program["id"])
    workouts = get_workouts_for_program(db, program["id"])
    done_count = len([w for w in workouts if w["id"] in done_ids])

    return render_template(
        "member/player.html",
        workout=workout, program=program, plan=plan, plan_json=json.dumps(plan),
        totals=plan_totals(plan), streak=get_current_streak(db, user["id"]),
        already_done=workout_id in done_ids,
        week_done=done_count, week_total=len(workouts),
    )


@member_bp.route("/workouts/<int:workout_id>/finish", methods=["POST"])
@login_required
def finish(workout_id):
    """One save at the end of a session: completion, duration, how it felt,
    and every set that was logged."""
    db = get_db()
    user = current_user()
    workout, program, err = _workout_and_program(db, user, workout_id)
    if err:
        return jsonify({"error": "no_access"}), 403

    data = request.get_json(silent=True) or {}
    saved = save_session(
        db, user["id"], workout_id,
        duration_seconds=data.get("duration"),
        feel=data.get("feel"),
        note=data.get("note"),
        sets=data.get("sets") or [],
    )
    _complete_and_notify(db, user, workout_id)
    send_event("workout_completed", user["email"], user["name"],
               workout=workout["title"], program=program["slug"])
    return jsonify({
        "ok": True, "sets_logged": saved,
        "next": url_for("member.program_player", slug=program["slug"]),
    })
