from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, session, url_for
from app.database import get_db
from app.services import AuthService, EventService, RegistrationService

bp = Blueprint("main", __name__)
CATEGORIES = ["General", "Workshop", "Seminar", "Hackathon", "Club"]


def _payload():
    return request.get_json(silent=True) or request.form.to_dict()


def _respond(msg, code=200, extra=None):
    if request.is_json:
        body = {"message": msg, **(extra or {})}
        return jsonify(body), code
    flash(msg)
    return redirect(url_for("main.index"))


@bp.route("/")
def index():
    q = request.args.get("q", "")
    category = request.args.get("category", "All")
    user = session.get("user")
    student_id = user["id"] if user and user["role"] == "student" else None

    db = get_db(current_app.config["DB_PATH"])
    events = EventService(db, current_app.event_manager).list_events(q, category, student_id)
    db.close()
    return render_template(
        "index.html",
        events=events,
        user=user,
        logs=list(reversed(current_app.notifier.sent_logs[-10:])),
        active_channel=current_app.notifier.channel,
        categories=CATEGORIES,
        q=q,
        selected_category=category,
    )


@bp.route("/api/register", methods=["POST"])
def register():
    """Register a Student or Organizer account
    ---
    parameters:
      - name: body
        in: body
        schema:
          properties:
            username: {type: string}
            password: {type: string}
            role: {type: string, enum: [student, organizer]}
    responses:
      201: {description: Account created}
    """
    data = _payload()
    db = get_db(current_app.config["DB_PATH"])
    try:
        uid = AuthService(db).register_user(data["username"], data["password"], data.get("role", "student"))
        return _respond("Account created! Please log in.", 201, {"user_id": uid})
    except ValueError as e:
        return _respond(str(e), 400)
    finally:
        db.close()


@bp.route("/api/login", methods=["POST"])
def login():
    """Authenticate user and start session
    ---
    responses:
      200: {description: Logged in}
      401: {description: Invalid credentials}
    """
    data = _payload()
    db = get_db(current_app.config["DB_PATH"])
    user = AuthService(db).authenticate(data.get("username", ""), data.get("password", ""))
    db.close()
    if not user:
        return _respond("Invalid credentials", 401)
    session["user"] = {"id": user["id"], "username": user["username"], "role": user["role"]}
    return _respond(f"Welcome, {user['username']}!", 200, {"role": user["role"]})


@bp.route("/api/logout", methods=["POST"])
def logout():
    session.clear()
    return _respond("Logged out.")


@bp.route("/api/events", methods=["GET", "POST"])
def events():
    """List upcoming events (with optional search/category filter) or create a new event (Organizer)
    ---
    responses:
      200: {description: Event list}
      201: {description: Event created}
    """
    db = get_db(current_app.config["DB_PATH"])
    svc = EventService(db, current_app.event_manager)
    try:
        if request.method == "GET":
            q = request.args.get("q", "")
            category = request.args.get("category", "All")
            return jsonify(svc.list_events(q, category))
        user = session.get("user")
        if not user or user["role"] != "organizer":
            return _respond("Organizer access required", 403)
        d = _payload()
        eid = svc.create_event(
            d["title"], d["date"], d["venue"], d["seat_limit"], d.get("fee", 0), user["id"], d.get("category", "General")
        )
        return _respond("Event created!", 201, {"event_id": eid})
    except (ValueError, KeyError) as e:
        return _respond(str(e), 400)
    finally:
        db.close()


@bp.route("/api/events/<int:event_id>/update", methods=["POST", "PUT"])
def update_event(event_id):
    """Update event schedule and notify registered students
    ---
    responses:
      200: {description: Event updated}
    """
    user = session.get("user")
    if not user or user["role"] != "organizer":
        return _respond("Organizer access required", 403)
    d = _payload()
    db = get_db(current_app.config["DB_PATH"])
    try:
        EventService(db, current_app.event_manager).update_event(event_id, d["date"], d["venue"])
        return _respond("Event updated and students notified.")
    except ValueError as e:
        return _respond(str(e), 404)
    finally:
        db.close()


@bp.route("/api/events/<int:event_id>/cancel", methods=["POST", "DELETE"])
def cancel_event(event_id):
    """Cancel an event and notify registered students
    ---
    responses:
      200: {description: Event canceled}
    """
    user = session.get("user")
    if not user or user["role"] != "organizer":
        return _respond("Organizer access required", 403)
    db = get_db(current_app.config["DB_PATH"])
    try:
        EventService(db, current_app.event_manager).cancel_event(event_id)
        return _respond("Event canceled and students notified.")
    except ValueError as e:
        return _respond(str(e), 404)
    finally:
        db.close()


@bp.route("/api/events/<int:event_id>/book", methods=["POST"])
def book_event(event_id):
    """Book a seat for an event (processes fee if paid)
    ---
    responses:
      200: {description: Registration confirmed}
      400: {description: Capacity full or duplicate}
    """
    user = session.get("user")
    if not user:
        return _respond("Please log in first", 401)
    db = get_db(current_app.config["DB_PATH"])
    try:
        svc = RegistrationService(db, current_app.payment_adapter, current_app.event_manager)
        status = svc.register_student(event_id, user["id"], user["username"])
        return _respond(f"Registered! ({status})", 200, {"payment_status": status})
    except (ValueError, RuntimeError) as e:
        return _respond(str(e), 400)
    finally:
        db.close()


@bp.route("/api/events/<int:event_id>/unbook", methods=["POST", "DELETE"])
def unbook_event(event_id):
    """Cancel a student's own event registration
    ---
    responses:
      200: {description: Registration canceled}
      400: {description: Not registered or event unavailable}
    """
    user = session.get("user")
    if not user:
        return _respond("Please log in first", 401)
    db = get_db(current_app.config["DB_PATH"])
    try:
        svc = RegistrationService(db, current_app.payment_adapter, current_app.event_manager)
        svc.cancel_registration(event_id, user["id"], user["username"])
        return _respond("Registration canceled.")
    except ValueError as e:
        return _respond(str(e), 400)
    finally:
        db.close()


@bp.route("/api/notifications/channel", methods=["POST"])
def set_notification_channel():
    """Switch active notification channel (email or sms)
    ---
    responses:
      200: {description: Channel updated}
      400: {description: Unsupported channel}
    """
    channel = _payload().get("channel", "")
    try:
        current_app.notifier.set_channel(channel)
        return _respond(f"Notification channel switched to {channel.upper()}.")
    except ValueError as e:
        return _respond(str(e), 400)