from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import or_

from app.decorators import role_required
from app.extensions import db
from app.models import (ApprovalStatus, Complaint, Donation, DonationStatus, FoodRequest,
                        Ngo, Notification, RequestStatus, Role, User, utcnow)
from app.services import admin_service
from app.services.audit_service import log_action

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")

COMPLAINT_STATUSES = ("open", "in_review", "resolved")


@admin_bp.route("/")
@role_required(Role.ADMIN)
def dashboard():
    stats = {
        "users": User.query.filter(User.role != Role.ADMIN).count(),
        "ngos": Ngo.query.count(),
        "pending_ngos": Ngo.query.filter_by(approval_status=ApprovalStatus.PENDING).count(),
        "donations": Donation.query.count(),
        "completed": Donation.query.filter_by(status=DonationStatus.COMPLETED).count(),
        "requests": FoodRequest.query.filter_by(status=RequestStatus.OPEN).count(),
    }
    stats.update(admin_service.dashboard_extras())
    pending_ngos = (Ngo.query.filter_by(approval_status=ApprovalStatus.PENDING)
                    .order_by(Ngo.created_at.desc()).limit(5).all())
    return render_template("admin/dashboard.html", stats=stats, pending_ngos=pending_ngos)


# ---------- NGO approvals ----------
@admin_bp.route("/ngos")
@role_required(Role.ADMIN)
def ngos():
    status = request.args.get("status", "pending")
    page = request.args.get("page", 1, type=int)
    query = Ngo.query
    if status in (ApprovalStatus.PENDING, ApprovalStatus.APPROVED, ApprovalStatus.REJECTED):
        query = query.filter_by(approval_status=status)
    else:
        status = "all"
    pagination = query.order_by(Ngo.created_at.desc()).paginate(
        page=page, per_page=10, error_out=False)
    return render_template("admin/ngos.html", pagination=pagination, status=status)


def _review(ngo_id, new_status, reason=None):
    ngo = db.session.get(Ngo, ngo_id)
    if ngo is None:
        abort(404)
    ngo.approval_status = new_status
    ngo.reviewed_by = current_user.id
    ngo.reviewed_at = utcnow()
    ngo.rejection_reason = reason
    log_action(f"ngo_{new_status}", "ngo", ngo.id, reason or ngo.org_name)
    if new_status == ApprovalStatus.APPROVED:
        msg = "Your NGO registration was approved. You can now use FoodBridge."
    else:
        msg = "Your NGO registration was not approved."
    db.session.add(Notification(user_id=ngo.user_id, message=msg))
    db.session.commit()
    return ngo


@admin_bp.route("/ngos/<int:ngo_id>/approve", methods=["POST"])
@role_required(Role.ADMIN)
def approve_ngo(ngo_id):
    ngo = _review(ngo_id, ApprovalStatus.APPROVED)
    flash(f"{ngo.org_name} approved.", "success")
    return redirect(url_for("admin.ngos", status=request.args.get("status", "pending")))


@admin_bp.route("/ngos/<int:ngo_id>/reject", methods=["POST"])
@role_required(Role.ADMIN)
def reject_ngo(ngo_id):
    reason = (request.form.get("reason") or "").strip()[:255]
    if not reason:
        flash("Please enter a reason for rejection.", "danger")
        return redirect(url_for("admin.ngos"))
    ngo = _review(ngo_id, ApprovalStatus.REJECTED, reason)
    flash(f"{ngo.org_name} rejected.", "info")
    return redirect(url_for("admin.ngos", status=request.args.get("status", "pending")))


# ---------- Users ----------
@admin_bp.route("/users")
@role_required(Role.ADMIN)
def users():
    role = request.args.get("role", "")
    q = (request.args.get("q") or "").strip()[:100]
    page = request.args.get("page", 1, type=int)
    query = User.query
    if role in Role.ALL:
        query = query.filter_by(role=role)
    else:
        role = ""
    if q:
        like = f"%{q}%"
        query = query.filter(or_(User.email.ilike(like), User.full_name.ilike(like)))
    pagination = query.order_by(User.created_at.desc(), User.id.desc()).paginate(
        page=page, per_page=15, error_out=False)
    return render_template("admin/users.html", pagination=pagination, role=role, q=q,
                           roles=Role.ALL)


@admin_bp.route("/users/<int:user_id>/toggle", methods=["POST"])
@role_required(Role.ADMIN)
def toggle_user(user_id):
    user = db.session.get(User, user_id)
    if user is None:
        abort(404)
    if user.role == Role.ADMIN or user.id == current_user.id:
        flash("Admin accounts cannot be deactivated here.", "danger")
    else:
        user.is_active_account = not user.is_active_account
        action = "user_activated" if user.is_active_account else "user_deactivated"
        log_action(action, "user", user.id, user.email)
        db.session.commit()
        flash(f"{user.email} {'activated' if user.is_active_account else 'deactivated'}.",
              "success")
    return redirect(url_for("admin.users", role=request.args.get("role") or None,
                            q=request.args.get("q") or None))


# ---------- Complaints ----------
@admin_bp.route("/complaints")
@role_required(Role.ADMIN)
def complaints():
    status = request.args.get("status", "open")
    page = request.args.get("page", 1, type=int)
    query = Complaint.query
    if status in COMPLAINT_STATUSES:
        query = query.filter_by(status=status)
    else:
        status = "all"
    pagination = query.order_by(Complaint.created_at.desc(), Complaint.id.desc()).paginate(
        page=page, per_page=10, error_out=False)
    return render_template("admin/complaints.html", pagination=pagination, status=status,
                           statuses=COMPLAINT_STATUSES)


@admin_bp.route("/complaints/<int:complaint_id>/status", methods=["POST"])
@role_required(Role.ADMIN)
def complaint_status(complaint_id):
    c = db.session.get(Complaint, complaint_id)
    if c is None:
        abort(404)
    new = request.form.get("status")
    if new not in COMPLAINT_STATUSES:
        flash("Invalid status.", "danger")
    else:
        c.status = new
        log_action(f"complaint_{new}", "complaint", c.id, c.subject)
        db.session.add(Notification(
            user_id=c.user_id,
            message=f"Your complaint '{c.subject[:80]}' is now {new.replace('_', ' ')}."))
        db.session.commit()
        flash("Complaint updated.", "success")
    return redirect(url_for("admin.complaints", status=request.args.get("status") or None))


# ---------- Overviews and reports ----------
@admin_bp.route("/feedback")
@role_required(Role.ADMIN)
def feedback():
    return render_template("admin/feedback.html", f=admin_service.feedback_overview())


@admin_bp.route("/voting")
@role_required(Role.ADMIN)
def voting():
    return render_template("admin/voting.html", v=admin_service.voting_activity())


@admin_bp.route("/reports")
@role_required(Role.ADMIN)
def reports():
    by_status = admin_service.donations_by_status()
    monthly = admin_service.donations_by_month()
    fb = admin_service.feedback_overview()
    chart = {"status_labels": [s for s, _ in by_status],
             "status_values": [n for _, n in by_status],
             "month_labels": list(monthly.keys()),
             "month_values": list(monthly.values()),
             "ratings": fb["ratings"]}
    return render_template("admin/reports.html", chart=chart,
                           activity=admin_service.ngo_activity(), fb=fb)