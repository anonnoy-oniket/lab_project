import sqlite3

DB_PATH = "eventhub.db"


def get_db(db_path=DB_PATH):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path=DB_PATH):
    conn = get_db(db_path)
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            category TEXT DEFAULT 'General',
            date TEXT NOT NULL,
            venue TEXT NOT NULL,
            seat_limit INTEGER NOT NULL,
            fee REAL DEFAULT 0,
            status TEXT DEFAULT 'ACTIVE',
            organizer_id INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS registrations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id INTEGER NOT NULL,
            student_id INTEGER NOT NULL,
            payment_status TEXT NOT NULL,
            UNIQUE(event_id, student_id)
        );
    """)
    # Safe migration if an older eventhub.db already exists
    cols = [r["name"] for r in conn.execute("PRAGMA table_info(events)").fetchall()]
    if "category" not in cols:
        conn.execute("ALTER TABLE events ADD COLUMN category TEXT DEFAULT 'General'")
    conn.commit()
    conn.close()