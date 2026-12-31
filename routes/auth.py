"""Authentication blueprint, session helpers, CSRF checks, and role guards."""

from __future__ import annotations

import hmac
import re
import secrets
from collections.abc import Callable
from functools import wraps
from typing import Any
from urllib.parse import urlparse

from flask import (
    Blueprint,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from models.user import VALID_ROLES, create_user, find_user_by_email, find_user_by_id

auth_bp = Blueprint("auth", __name__)

EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128
MAX_NAME_LENGTH = 100


def get_csrf_token() -> str:
    """Return (and lazily create) the session-bound CSRF token."""
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


def validate_csrf_token(submitted_token: str | None) -> bool:
    """Constant-time validation of a submitted CSRF token."""
    expected = session.get("_csrf_token")
    if not expected or not submitted_token:
        return False
    return hmac.compare_digest(str(expected), str(submitted_token))


def dashboard_url_for_role(role: str) -> str:
    """Return the role-appropriate dashboard URL."""
    if role == "freelancer":
        return url_for("freelancer.dashboard")
    return url_for("client.dashboard")


def _is_safe_next_url(target: str | None) -> bool:
    """Allow only relative internal redirects to prevent open redirects."""
    if not target:
        return False
    parsed = urlparse(target)
    return not parsed.scheme and not parsed.netloc and target.startswith("/") and not target.startswith("//")


def load_logged_in_user() -> None:
    """Populate g.user from the authenticated session, clearing stale IDs."""
    user_id = session.get("user_id")
    if user_id is None:
        g.user = None
        return

    user = find_user_by_id(int(user_id))
    if user is None:
        session.clear()
        g.user = None
        return

    g.user = user


def login_required(view: Callable[..., Any]) -> Callable[..., Any]:
    """Require an authenticated user for a route."""

    @wraps(view)
    def wrapped_view(*args: Any, **kwargs: Any) -> Any:
        if g.user is None:
            flash("Please sign in to access that page.", "info")
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)

    return wrapped_view


def role_required(required_role: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Require both authentication and a specific user role."""

    def decorator(view: Callable[..., Any]) -> Callable[..., Any]:
        @wraps(view)
        def wrapped_view(*args: Any, **kwargs: Any) -> Any:
            if g.user is None:
                flash("Please sign in to access your dashboard.", "info")
                return redirect(url_for("auth.login", next=request.path))
            if g.user["role"] != required_role:
                abort(403)
            return view(*args, **kwargs)

        return wrapped_view

    return decorator


def _validate_registration_form(form: Any) -> tuple[dict[str, str], list[str]]:
    full_name = (form.get("full_name") or "").strip()
    email = (form.get("email") or "").strip().lower()
    password = form.get("password") or ""
    confirm_password = form.get("confirm_password") or ""
    role = (form.get("role") or "client").strip().lower()

    errors: list[str] = []

    if len(full_name) < 2:
        errors.append("Please enter your full name (at least 2 characters).")
    elif len(full_name) > MAX_NAME_LENGTH:
        errors.append(f"Full name must be {MAX_NAME_LENGTH} characters or fewer.")

    if not EMAIL_PATTERN.match(email):
        errors.append("Please enter a valid email address.")

    if role not in VALID_ROLES:
        errors.append("Please choose either Client or Freelancer as your account role.")
        role = "client"

    if len(password) < MIN_PASSWORD_LENGTH:
        errors.append(f"Password must be at least {MIN_PASSWORD_LENGTH} characters long.")
    elif len(password) > MAX_PASSWORD_LENGTH:
        errors.append(f"Password must be {MAX_PASSWORD_LENGTH} characters or fewer.")
    elif not any(ch.isalpha() for ch in password) or not any(ch.isdigit() for ch in password):
        errors.append("Password must include at least one letter and one number.")

    if password != confirm_password:
        errors.append("Password confirmation does not match.")

    values = {"full_name": full_name, "email": email, "role": role}
    return values, errors


@auth_bp.route("/register", methods=["GET", "POST"])
def register() -> Any:
    """Render and process account registration with role selection."""
    if g.user is not None:
        return redirect(dashboard_url_for_role(g.user["role"]))

    requested_role = (request.args.get("role") or "client").strip().lower()
    if requested_role not in VALID_ROLES:
        requested_role = "client"

    form_data = {"full_name": "", "email": "", "role": requested_role}

    if request.method == "POST":
        if not validate_csrf_token(request.form.get("csrf_token")):
            flash("Your form session expired. Please try again.", "error")
            return render_template("register.html", form_data=form_data, errors=[]), 400

        form_data, errors = _validate_registration_form(request.form)

        if not errors and find_user_by_email(form_data["email"]) is not None:
            errors.append("An account with that email already exists. Try signing in instead.")

        if errors:
            return render_template("register.html", form_data=form_data, errors=errors), 400

        password_hash = generate_password_hash(request.form["password"])
        user = create_user(
            full_name=form_data["full_name"],
            email=form_data["email"],
            password_hash=password_hash,
            role=form_data["role"],
        )

        # Regenerate session state cleanly on sign-up.
        session.clear()
        session["user_id"] = user["id"]
        session["role"] = user["role"]
        get_csrf_token()

        role_label = "Client" if user["role"] == "client" else "Freelancer"
        flash(f"Welcome to BriefReady, {user['full_name']}! Your {role_label} account is ready.", "success")
        return redirect(dashboard_url_for_role(user["role"]))

    return render_template("register.html", form_data=form_data, errors=[])


@auth_bp.route("/login", methods=["GET", "POST"])
def login() -> Any:
    """Render and process user sign-in."""
    if g.user is not None:
        return redirect(dashboard_url_for_role(g.user["role"]))

    form_data = {"email": ""}
    next_url = request.args.get("next") or request.form.get("next") or ""

    if request.method == "POST":
        if not validate_csrf_token(request.form.get("csrf_token")):
            flash("Your form session expired. Please try again.", "error")
            return render_template("login.html", form_data=form_data, next_url=next_url, errors=[]), 400

        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        form_data["email"] = email

        errors: list[str] = []
        if not EMAIL_PATTERN.match(email):
            errors.append("Please enter a valid email address.")
        if not password:
            errors.append("Please enter your password.")

        if errors:
            return render_template("login.html", form_data=form_data, next_url=next_url, errors=errors), 400

        user = find_user_by_email(email)
        if user is None or not check_password_hash(user["password_hash"], password):
            errors.append("Invalid email or password. Please check your credentials and try again.")
            return render_template("login.html", form_data=form_data, next_url=next_url, errors=errors), 401

        session.clear()
        session["user_id"] = user["id"]
        session["role"] = user["role"]
        get_csrf_token()

        flash(f"Welcome back, {user['full_name']}.", "success")
        if _is_safe_next_url(next_url):
            return redirect(next_url)
        return redirect(dashboard_url_for_role(user["role"]))

    return render_template("login.html", form_data=form_data, next_url=next_url, errors=[])


@auth_bp.route("/logout", methods=["POST"])
def logout() -> Any:
    """Sign out the current user with CSRF protection."""
    if not validate_csrf_token(request.form.get("csrf_token")):
        flash("Unable to verify logout request. Please try again.", "error")
        return redirect(url_for("index"))

    session.clear()
    flash("You have been signed out safely.", "info")
    return redirect(url_for("index"))
