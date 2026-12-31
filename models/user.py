"""User and freelancer profile data-access helpers."""

from __future__ import annotations

import sqlite3
from typing import Any

from database.db import get_db

VALID_ROLES = ("client", "freelancer")


def _row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


def find_user_by_email(email: str) -> dict[str, Any] | None:
    """Fetch a user record by email (case-insensitive)."""
    conn = get_db()
    row = conn.execute(
        """
        SELECT id, full_name, email, password_hash, role, created_at, updated_at
        FROM users
        WHERE email = ?
        """,
        (email.strip().lower(),),
    ).fetchone()
    return _row_to_dict(row)


def find_user_by_id(user_id: int) -> dict[str, Any] | None:
    """Fetch a safe public user projection by ID (excludes password hash)."""
    conn = get_db()
    row = conn.execute(
        """
        SELECT id, full_name, email, role, created_at, updated_at
        FROM users
        WHERE id = ?
        """,
        (user_id,),
    ).fetchone()
    return _row_to_dict(row)


def create_user(
    full_name: str,
    email: str,
    password_hash: str,
    role: str,
) -> dict[str, Any]:
    """Insert a new user and initialize a freelancer profile when applicable."""
    normalized_role = role.strip().lower()
    if normalized_role not in VALID_ROLES:
        raise ValueError(f"Invalid role: {role}")

    conn = get_db()
    cursor = conn.execute(
        """
        INSERT INTO users (full_name, email, password_hash, role)
        VALUES (?, ?, ?, ?)
        """,
        (full_name.strip(), email.strip().lower(), password_hash, normalized_role),
    )
    user_id = int(cursor.lastrowid)

    if normalized_role == "freelancer":
        conn.execute(
            """
            INSERT INTO freelancer_profiles (user_id)
            VALUES (?)
            """,
            (user_id,),
        )

    conn.commit()
    created = find_user_by_id(user_id)
    if created is None:
        raise RuntimeError("Failed to retrieve newly created user.")
    return created


def get_freelancer_profile(user_id: int) -> dict[str, Any] | None:
    """Fetch freelancer profile metadata for a user ID."""
    conn = get_db()
    row = conn.execute(
        """
        SELECT id, user_id, headline, bio, skills, starting_price, currency, availability, updated_at
        FROM freelancer_profiles
        WHERE user_id = ?
        """,
        (user_id,),
    ).fetchone()
    return _row_to_dict(row)
