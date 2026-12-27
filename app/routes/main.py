"""Public application routes."""

from flask import Blueprint, redirect, render_template, url_for
from flask_login import current_user

from app.incidents.routes import monitor_context


main_bp = Blueprint("main", __name__)


@main_bp.get("/")
def home():
    """Open the incident board or the signed-in user's operational dashboard."""
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))
    return render_template("home.html", **monitor_context())
