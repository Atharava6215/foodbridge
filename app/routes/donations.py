import os

from flask import (Blueprint, abort, current_app, flash, redirect, render_template,
                   request, send_from_directory, url_for)
from flask_login import current_user, login_required

from app.decorators import role_required
from app.extensions import db
from app.forms.donation_forms import DonationForm
from app.models import ApprovalStatus, Donation, DonationImage, DonationStatus as S, Role
from app.services import donation_service, upload_service
from app.services.menu_service import now_local

donation_bp = Blueprint("donations", __name__, url_prefix="/donations")


def _approved_ngo():
    ngo = current_user.ngo
    if ngo is None or ngo.approval_status != ApprovalStatus.APPROVED:
        abort(403)
    return ngo


def _donor_profile():
    dp = current_user.donor_profile
    if dp is None:
        abort(403)
    return dp


def _flash(result):
    ok, message = result
    flash(message, "success" if ok else "danger")


def _viewer(d):
    """Who may see this donation. Returns {'pickup': bool} or None (= not allowed)."""
    role = current_user.role
    if role == Role.ADMIN:
        return {"pickup": True}
    if role == Role.DONOR:
        dp = current_user.donor_profile
        if dp and d.donor_id == dp.id:
            return {"pickup": True}
    if role == Role.NGO:
        ngo = current_user.ngo
        if ngo and ngo.approval_status == ApprovalStatus.APPROVED:
            if d.ngo_id == ngo.id:
                return {"pickup": True}
            if d.status == S.PENDING and d.pickup_deadline > now_local():
                return {"pickup": False}      # listing visible, pickup details hidden
    return None


def _list(query, title, mode, endpoint, filterable=True):
    status = request.args.get("status")
    if filterable and status in S.ALL:
        query = query.filter(Donation.status == status)
    else:
        status = None
    page = request.args.get("page", 1, type=int)
    pagination = (query.order_by(Donation.created_at.desc(), Donation.id.desc())
                  .paginate(page=page, per_page=10, error_out=False))
    return render_template("donations/list.html", pagination=pagination, title=title,
                           mode=mode, endpoint=endpoint, status=status,
                           statuses=S.ALL if filterable else None)


# ---------- Donor ----------
@donation_bp.route("/new", methods=["GET", "POST"])
@role_required(Role.DONOR)
def donor_new():
    donor = _donor_profile()
    donation_service.ensure_default_categories()
    form = DonationForm()
    form.category_id.choices = [(c.id, c.name) for c in donation_service.donation_categories()]
    if form.validate_on_submit():
        try:
            image = upload_service.save_donation_image(form.image.data)
        except upload_service.UploadError as e:
            form.image.errors = list(form.image.errors) + [str(e)]
            return render_template("donations/form.html", form=form)
        fields = dict(
            food_name=form.food_name.data.strip(), food_type=form.food_type.data,
            quantity=form.quantity.data, unit=form.unit.data,
            prepared_at=form.prepared_at.data, pickup_deadline=form.pickup_deadline.data,
            storage_condition=form.storage_condition.data,
            allergen_info=(form.allergen_info.data or "").strip() or None,
            packaging_info=(form.packaging_info.data or "").strip() or None,
            pickup_address=form.pickup_address.data.strip(),
            pickup_from=form.pickup_from.data, pickup_to=form.pickup_to.data)
        d = donation_service.create_donation(donor, form.category_id.data, fields, image)
        flash("Donation listed. NGOs can now see it.", "success")
        return redirect(url_for("donations.detail", donation_id=d.id))
    return render_template("donations/form.html", form=form)


@donation_bp.route("/mine")
@role_required(Role.DONOR)
def donor_list():
    donor = _donor_profile()
    donation_service.expire_overdue()
    return _list(Donation.query.filter_by(donor_id=donor.id), "My donations",
                 "donor", "donations.donor_list")


@donation_bp.route("/<int:donation_id>/cancel", methods=["POST"])
@role_required(Role.DONOR)
def cancel(donation_id):
    _flash(donation_service.cancel(donation_id, _donor_profile()))
    return redirect(url_for("donations.detail", donation_id=donation_id))


@donation_bp.route("/<int:donation_id>/ready", methods=["POST"])
@role_required(Role.DONOR)
def ready(donation_id):
    _flash(donation_service.mark_ready(donation_id, _donor_profile()))
    return redirect(url_for("donations.detail", donation_id=donation_id))


# ---------- NGO ----------
@donation_bp.route("/available")
@role_required(Role.NGO)
def ngo_available():
    _approved_ngo()
    donation_service.expire_overdue()
    q = Donation.query.filter(Donation.status == S.PENDING,
                              Donation.pickup_deadline > now_local())
    return _list(q, "Available donations", "available", "donations.ngo_available",
                 filterable=False)


@donation_bp.route("/accepted")
@role_required(Role.NGO)
def ngo_accepted():
    ngo = _approved_ngo()
    donation_service.expire_overdue()
    return _list(Donation.query.filter_by(ngo_id=ngo.id), "Our donations (accepted / handled)",
                 "ngo", "donations.ngo_accepted")


@donation_bp.route("/<int:donation_id>/accept", methods=["POST"])
@role_required(Role.NGO)
def accept(donation_id):
    _flash(donation_service.accept(donation_id, _approved_ngo()))
    return redirect(url_for("donations.detail", donation_id=donation_id))


@donation_bp.route("/<int:donation_id>/reject", methods=["POST"])
@role_required(Role.NGO)
def reject(donation_id):
    _flash(donation_service.reject(donation_id, _approved_ngo(), request.form.get("reason")))
    return redirect(url_for("donations.detail", donation_id=donation_id))


@donation_bp.route("/<int:donation_id>/collected", methods=["POST"])
@role_required(Role.NGO)
def collected(donation_id):
    _flash(donation_service.mark_collected(donation_id, _approved_ngo()))
    return redirect(url_for("donations.detail", donation_id=donation_id))


@donation_bp.route("/<int:donation_id>/completed", methods=["POST"])
@role_required(Role.NGO)
def completed(donation_id):
    _flash(donation_service.mark_completed(donation_id, _approved_ngo()))
    return redirect(url_for("donations.detail", donation_id=donation_id))


# ---------- Admin ----------
@donation_bp.route("/all")
@role_required(Role.ADMIN)
def admin_list():
    donation_service.expire_overdue()
    return _list(Donation.query, "All donations", "admin", "donations.admin_list")


# ---------- Shared ----------
@donation_bp.route("/<int:donation_id>")
@login_required
def detail(donation_id):
    donation_service.expire_overdue()
    d = db.session.get(Donation, donation_id)
    if d is None:
        abort(404)
    viewer = _viewer(d)
    if viewer is None:
        abort(404)
    role = current_user.role
    own_ngo = role == Role.NGO and d.ngo_id == current_user.ngo.id
    actions = {
        "cancel": role == Role.DONOR and d.status in (S.PENDING, S.ACCEPTED),
        "ready": role == Role.DONOR and d.status == S.ACCEPTED,
        "decide": role == Role.NGO and d.status == S.PENDING,
        "collected": own_ngo and d.status == S.READY_FOR_PICKUP,
        "completed": own_ngo and d.status == S.COLLECTED,
    }
    return render_template("donations/detail.html", d=d, show_pickup=viewer["pickup"],
                           actions=actions)


@donation_bp.route("/image/<int:image_id>")
@login_required
def image(image_id):
    img = db.session.get(DonationImage, image_id)
    if img is None or _viewer(img.donation) is None:
        abort(404)
    return send_from_directory(upload_service.upload_dir(), img.stored_filename)