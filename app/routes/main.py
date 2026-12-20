from flask import Blueprint, jsonify, redirect, render_template, url_for
from flask_login import current_user, login_required
from sqlalchemy import text

from app.extensions import db

main_bp = Blueprint("main", __name__)

ROLE_HOME = {
    "admin": "admin.dashboard",
    "ngo": "ngo.dashboard",
    "donor": "user.donor_dashboard",
    "beneficiary": "user.beneficiary_dashboard",
}


@main_bp.route("/")
def index():
    return render_template("index.html")


@main_bp.route("/dashboard")
@login_required
def dashboard():
    """Send each role to its own dashboard."""
    return redirect(url_for(ROLE_HOME[current_user.role]))


@main_bp.route("/health")
def health():
    """Checks that the app is up and the database is reachable."""
    try:
        db.session.execute(text("SELECT 1"))
        return jsonify(status="ok", database="connected")
    except Exception:
        return jsonify(status="error", database="unreachable"), 503