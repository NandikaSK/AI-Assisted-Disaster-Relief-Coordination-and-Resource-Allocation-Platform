"""Public registration, sign-in, and sign-out routes."""

from __future__ import annotations

from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_user, logout_user
from sqlalchemy.exc import IntegrityError

from app.auth.forms import LoginForm, RegistrationForm
from app.auth.services import find_user_by_email, register_user


auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    """Create a non-privileged user account."""
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))

    form = RegistrationForm()
    if form.validate_on_submit():
        try:
            register_user(
                full_name=form.full_name.data,
                email=form.email.data,
                phone=form.phone.data,
                password=form.password.data,
                role=form.role.data,
            )
        except (IntegrityError, ValueError) as error:
            # The service validates first; this safely handles a rare concurrent duplicate.
            from app.extensions import db

            db.session.rollback()
            flash(str(error) if isinstance(error, ValueError) else "An account already uses those details.", "danger")
        else:
            flash("Your account has been created. Please sign in.", "success")
            return redirect(url_for("auth.login"))

    return render_template("auth/register.html", form=form)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    """Authenticate a user and begin a protected session."""
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))

    form = LoginForm()
    if form.validate_on_submit():
        retry = current_app.extensions["login_windows"].retry_after(
            request.remote_addr, form.email.data.strip().casefold()
        )
        if retry:
            flash("Too many sign-in attempts. Please try again shortly.", "danger")
            return render_template("auth/login.html", form=form), 429, {"Retry-After": str(retry)}
        user = find_user_by_email(form.email.data)
        if user is None or not user.can_sign_in or not user.check_password(form.password.data):
            flash("Invalid email address or password.", "danger")
        else:
            session.clear()
            login_user(user, remember=form.remember_me.data)
            next_url = request.args.get("next")
            # Relative routes only; avoids open redirect vulnerabilities.
            if not next_url or not next_url.startswith("/") or next_url.startswith("//") or "\\" in next_url or any(ord(c) < 32 for c in next_url):
                next_url = url_for("dashboard.index")
            return redirect(next_url)

    return render_template("auth/login.html", form=form)


@auth_bp.post("/logout")
def logout():
    """End the current authenticated session."""
    logout_user()
    flash("You have been signed out.", "info")
    return redirect(url_for("main.home"))
