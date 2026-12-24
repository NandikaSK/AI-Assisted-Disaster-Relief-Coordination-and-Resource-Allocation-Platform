"""Public application routes."""

from flask import Blueprint, render_template


main_bp = Blueprint("main", __name__)


@main_bp.get("/")
def home():
    """Render the public application health-check page."""
    return render_template("home.html")
