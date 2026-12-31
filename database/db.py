"""SQLite database connection management and schema initialization."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from flask import Flask, current_app, g

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('client', 'freelancer')),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS freelancer_profiles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL UNIQUE,
    headline TEXT NOT NULL DEFAULT '',
    bio TEXT NOT NULL DEFAULT '',
    skills TEXT NOT NULL DEFAULT '',
    starting_price REAL CHECK (starting_price IS NULL OR starting_price >= 0),
    currency TEXT NOT NULL DEFAULT 'USD',
    availability TEXT NOT NULL DEFAULT 'open' CHECK (availability IN ('open', 'limited', 'booked')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS designs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    freelancer_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    category TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    preview_image TEXT NOT NULL DEFAULT '',
    demo_url TEXT NOT NULL DEFAULT '',
    base_price REAL NOT NULL CHECK (base_price >= 0),
    currency TEXT NOT NULL DEFAULT 'USD',
    delivery_days INTEGER NOT NULL DEFAULT 14 CHECK (delivery_days > 0),
    is_published INTEGER NOT NULL DEFAULT 0 CHECK (is_published IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (freelancer_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id INTEGER NOT NULL,
    freelancer_id INTEGER,
    design_id INTEGER,
    title TEXT NOT NULL,
    raw_idea TEXT NOT NULL DEFAULT '',
    structured_brief TEXT,
    budget_min REAL CHECK (budget_min IS NULL OR budget_min >= 0),
    budget_max REAL CHECK (budget_max IS NULL OR budget_max >= 0),
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'submitted', 'in_review', 'quoted', 'active', 'completed', 'cancelled')),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (client_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY (freelancer_id) REFERENCES users (id) ON DELETE SET NULL,
    FOREIGN KEY (design_id) REFERENCES designs (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS quotations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL,
    freelancer_id INTEGER NOT NULL,
    amount REAL NOT NULL CHECK (amount >= 0),
    currency TEXT NOT NULL DEFAULT 'USD',
    timeline_days INTEGER NOT NULL CHECK (timeline_days > 0),
    scope_summary TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'accepted', 'declined', 'withdrawn')),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (project_id) REFERENCES projects (id) ON DELETE CASCADE,
    FOREIGN KEY (freelancer_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL,
    sender_id INTEGER NOT NULL,
    body TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (project_id) REFERENCES projects (id) ON DELETE CASCADE,
    FOREIGN KEY (sender_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_designs_published_category
    ON designs (is_published, category, base_price);
CREATE INDEX IF NOT EXISTS idx_designs_freelancer
    ON designs (freelancer_id);
CREATE INDEX IF NOT EXISTS idx_projects_client
    ON projects (client_id, status);
CREATE INDEX IF NOT EXISTS idx_projects_freelancer
    ON projects (freelancer_id, status);
CREATE INDEX IF NOT EXISTS idx_quotations_project
    ON quotations (project_id);
CREATE INDEX IF NOT EXISTS idx_messages_project_created
    ON messages (project_id, created_at);
"""


def _open_connection(database_path: str) -> sqlite3.Connection:
    """Open a configured SQLite connection."""
    if database_path != ":memory:":
        Path(database_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(database_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    if database_path != ":memory:":
        conn.execute("PRAGMA journal_mode = WAL;")
    return conn


def get_db() -> sqlite3.Connection:
    """Return the per-request SQLite connection."""
    if "db" not in g:
        g.db = _open_connection(current_app.config["DATABASE_PATH"])
    return g.db


def close_db(error: BaseException | None = None) -> None:
    """Close the per-request SQLite connection if open."""
    del error  # unused parameter required by Flask teardown signature
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_db(app: Flask | None = None) -> None:
    """Create database tables and indexes if they do not yet exist."""
    if app is not None:
        with app.app_context():
            conn = get_db()
            conn.executescript(SCHEMA_SQL)
            conn.commit()
    else:
        conn = get_db()
        conn.executescript(SCHEMA_SQL)
        conn.commit()


def check_db_health() -> tuple[bool, str]:
    """Verify database connectivity and return (is_healthy, detail)."""
    try:
        conn = get_db()
        conn.execute("SELECT 1").fetchone()
        return True, "connected"
    except sqlite3.Error as exc:
        return False, str(exc)


def register_db_commands(app: Flask) -> None:
    """Register database teardown hooks and Flask CLI commands."""
    app.teardown_appcontext(close_db)

    @app.cli.command("init-db")
    def init_db_command() -> None:
        """Initialize the BriefReady SQLite database schema."""
        init_db()
        print(f"Initialized database at {app.config['DATABASE_PATH']}")
