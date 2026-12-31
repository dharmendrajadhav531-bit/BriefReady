"""User and freelancer profile data-access helpers."""

from __future__ import annotations

import sqlite3
from typing import Any

from database.db import get_db

VALID_ROLES = ("client", "freelancer")
VALID_AVAILABILITY = ("open", "limited", "booked")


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
        SELECT
            id, user_id, headline, bio, skills, technologies,
            experience, portfolio_url, portfolio_summary,
            starting_price, currency, availability, updated_at
        FROM freelancer_profiles
        WHERE user_id = ?
        """,
        (user_id,),
    ).fetchone()
    return _row_to_dict(row)


def update_freelancer_profile(
    user_id: int,
    headline: str,
    bio: str,
    skills: str,
    technologies: str,
    experience: str,
    portfolio_url: str,
    portfolio_summary: str,
    starting_price: float | None,
    currency: str,
    availability: str,
) -> dict[str, Any]:
    """Create or update the authenticated freelancer's own profile record."""
    normalized_availability = availability.strip().lower()
    if normalized_availability not in VALID_AVAILABILITY:
        normalized_availability = "open"

    conn = get_db()
    conn.execute(
        """
        INSERT INTO freelancer_profiles (
            user_id, headline, bio, skills, technologies, experience,
            portfolio_url, portfolio_summary, starting_price, currency,
            availability, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
        ON CONFLICT(user_id) DO UPDATE SET
            headline = excluded.headline,
            bio = excluded.bio,
            skills = excluded.skills,
            technologies = excluded.technologies,
            experience = excluded.experience,
            portfolio_url = excluded.portfolio_url,
            portfolio_summary = excluded.portfolio_summary,
            starting_price = excluded.starting_price,
            currency = excluded.currency,
            availability = excluded.availability,
            updated_at = datetime('now')
        """,
        (
            int(user_id),
            headline.strip(),
            bio.strip(),
            skills.strip(),
            technologies.strip(),
            experience.strip(),
            portfolio_url.strip(),
            portfolio_summary.strip(),
            starting_price,
            (currency or "USD").strip().upper(),
            normalized_availability,
        ),
    )
    conn.commit()
    updated = get_freelancer_profile(user_id)
    if updated is None:
        raise RuntimeError("Failed to retrieve updated freelancer profile.")
    return updated


def compute_profile_completion(profile: dict[str, Any] | None) -> dict[str, Any]:
    """Compute honest profile completion progress for the freelancer dashboard."""
    checks: list[tuple[str, bool]] = [
        ("Professional headline", bool(profile and (profile.get("headline") or "").strip())),
        ("Biography", bool(profile and (profile.get("bio") or "").strip())),
        ("Skills", bool(profile and (profile.get("skills") or "").strip())),
        ("Technologies", bool(profile and (profile.get("technologies") or "").strip())),
        ("Experience summary", bool(profile and (profile.get("experience") or "").strip())),
        (
            "Portfolio details",
            bool(
                profile
                and (
                    (profile.get("portfolio_url") or "").strip()
                    or (profile.get("portfolio_summary") or "").strip()
                )
            ),
        ),
        (
            "Starting price",
            bool(profile and profile.get("starting_price") is not None),
        ),
    ]
    completed = [label for label, done in checks if done]
    missing = [label for label, done in checks if not done]
    percent = round((len(completed) / len(checks)) * 100) if checks else 0
    return {
        "percent": percent,
        "completed_count": len(completed),
        "total_count": len(checks),
        "completed": completed,
        "missing": missing,
    }
