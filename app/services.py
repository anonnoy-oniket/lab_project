from werkzeug.security import generate_password_hash, check_password_hash


class AuthService:
    def __init__(self, db):
        self.db = db

    def register_user(self, username: str, password: str, role: str = "student") -> int:
        if role not in ("student", "organizer"):
            raise ValueError("Role must be 'student' or 'organizer'")
        if self.db.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone():
            raise ValueError("Username already exists")
        cur = self.db.execute(
            "INSERT INTO users (username, password, role) VALUES (?, ?, ?)",
            (username, generate_password_hash(password), role),
        )
        self.db.commit()
        return cur.lastrowid

    def authenticate(self, username: str, password: str):
        row = self.db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if row and check_password_hash(row["password"], password):
            return dict(row)
        return None


class EventService:
    def __init__(self, db, event_manager):
        self.db = db
        self.event_manager = event_manager

    def create_event(self, title, date, venue, seat_limit, fee, organizer_id, category="General") -> int:
        if int(seat_limit) <= 0 or float(fee) < 0:
            raise ValueError("Seat limit must be > 0 and fee >= 0")
        cur = self.db.execute(
            "INSERT INTO events (title, category, date, venue, seat_limit, fee, organizer_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (title.strip(), category or "General", date, venue.strip(), int(seat_limit), float(fee), organizer_id),
        )
        self.db.commit()
        return cur.lastrowid

    def list_events(self, query: str = "", category: str = "", student_id: int | None = None):
        sql = """
            SELECT e.*, COUNT(r.id) AS booked
            FROM events e
            LEFT JOIN registrations r ON e.id = r.event_id
            WHERE 1=1
        """
        params = []
        if query and query.strip():
            sql += " AND (LOWER(e.title) LIKE ? OR LOWER(e.venue) LIKE ?)"
            like = f"%{query.strip().lower()}%"
            params.extend([like, like])
        if category and category != "All":
            sql += " AND e.category = ?"
            params.append(category)
        sql += " GROUP BY e.id ORDER BY e.id DESC"

        rows = [dict(r) for r in self.db.execute(sql, params).fetchall()]
        for ev in rows:
            ev["attendees"] = self._get_registered_users(ev["id"])
            if student_id:
                reg = self.db.execute(
                    "SELECT payment_status FROM registrations WHERE event_id = ? AND student_id = ?",
                    (ev["id"], student_id),
                ).fetchone()
                ev["is_registered"] = reg is not None
                ev["payment_status"] = reg["payment_status"] if reg else None
            else:
                ev["is_registered"] = False
                ev["payment_status"] = None
        return rows

    def _get_registered_users(self, event_id: int) -> list[str]:
        rows = self.db.execute("""
            SELECT u.username FROM registrations r
            JOIN users u ON u.id = r.student_id WHERE r.event_id = ?
        """, (event_id,)).fetchall()
        return [r["username"] for r in rows]

    def update_event(self, event_id: int, date: str, venue: str):
        ev = self.db.execute("SELECT title FROM events WHERE id = ?", (event_id,)).fetchone()
        if not ev:
            raise ValueError("Event not found")
        self.db.execute("UPDATE events SET date = ?, venue = ? WHERE id = ?", (date, venue, event_id))
        self.db.commit()
        self.event_manager.notify(ev["title"], f"Schedule updated: {date} at {venue}", self._get_registered_users(event_id))

    def cancel_event(self, event_id: int):
        ev = self.db.execute("SELECT title FROM events WHERE id = ?", (event_id,)).fetchone()
        if not ev:
            raise ValueError("Event not found")
        self.db.execute("UPDATE events SET status = 'CANCELED' WHERE id = ?", (event_id,))
        self.db.commit()
        self.event_manager.notify(ev["title"], "Event has been canceled.", self._get_registered_users(event_id))


class RegistrationService:
    def __init__(self, db, payment_processor, event_manager):
        self.db = db
        self.payment_processor = payment_processor
        self.event_manager = event_manager

    def register_student(self, event_id: int, student_id: int, student_name: str) -> str:
        ev = self.db.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
        if not ev or ev["status"] != "ACTIVE":
            raise ValueError("Event is unavailable")

        dup = self.db.execute(
            "SELECT id FROM registrations WHERE event_id = ? AND student_id = ?",
            (event_id, student_id),
        ).fetchone()
        if dup:
            raise ValueError("Already registered")

        count = self.db.execute(
            "SELECT COUNT(*) AS cnt FROM registrations WHERE event_id = ?", (event_id,)
        ).fetchone()["cnt"]
        if count >= ev["seat_limit"]:
            raise ValueError("Event is full")

        if ev["fee"] > 0:
            res = self.payment_processor.pay(student_id, ev["fee"])
            if not res.get("success"):
                raise RuntimeError("Payment failed")
            payment_status = f"PAID ({res['tx_id']})"
        else:
            payment_status = "FREE"

        self.db.execute(
            "INSERT INTO registrations (event_id, student_id, payment_status) VALUES (?, ?, ?)",
            (event_id, student_id, payment_status),
        )
        self.db.commit()
        self.event_manager.notify(ev["title"], f"Registration confirmed ({payment_status}).", [student_name])
        return payment_status

    def cancel_registration(self, event_id: int, student_id: int, student_name: str) -> None:
        ev = self.db.execute("SELECT title, status FROM events WHERE id = ?", (event_id,)).fetchone()
        if not ev or ev["status"] != "ACTIVE":
            raise ValueError("Event is unavailable")
        cur = self.db.execute(
            "DELETE FROM registrations WHERE event_id = ? AND student_id = ?",
            (event_id, student_id),
        )
        if cur.rowcount == 0:
            raise ValueError("You are not registered for this event")
        self.db.commit()
        self.event_manager.notify(ev["title"], "Registration canceled by student.", [student_name])