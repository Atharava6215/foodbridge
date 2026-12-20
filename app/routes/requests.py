from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.decorators import role_required
from app.extensions import db
from app.forms.request_forms import RequestForm
from app.models import ApprovalStatus, FoodCategory, FoodRequest, RequestStatus, Role
from app.services import donation_service, request_service

request_bp = Blueprint("requests", __name__, url_prefix="/requests")


def _ngo():
    ngo = current_user.ngo
    if ngo is None or ngo.approval_status != ApprovalStatus.APPROVED:
        abort(403)
    return ngo


def _categories():
    donation_service.ensure_default_categories()
    return (FoodCategory.query.filter(FoodCategory.is_active.is_(True),
                                      FoodCategory.kind.in_(("request", "both")))
            .order_by(FoodCategory.name).all())


@request_bp.route("/mine")
@role_required(Role.NGO)
def ngo_list():
    ngo = _ngo()
    page = request.args.get("page", 1, type=int)
    pagination = (FoodRequest.query.filter_by(ngo_id=ngo.id)
                  .order_by(FoodRequest.created_at.desc())
                  .paginate(page=page, per_page=10, error_out=False))
    return render_template("requests/list.html", pagination=pagination, mode="ngo",
                           title="Our food requests")


@request_bp.route("/new", methods=["GET", "POST"])
@role_required(Role.NGO)
def new():
    ngo = _ngo()
    form = RequestForm()
    form.category_id.choices = [(c.id, c.name) for c in _categories()]
    if form.validate_on_submit():
        request_service.create_request(
            ngo, form.category_id.data, form.item_name.data, form.quantity.data,
            form.unit.data, form.priority.data, form.required_by.data, form.notes.data)
        flash("Request posted.", "success")
        return redirect(url_for("requests.ngo_list"))
    return render_template("requests/form.html", form=form)


def _change(request_id, status):
    ngo = _ngo()
    req = db.session.get(FoodRequest, request_id)
    if req is None:
        abort(404)
    ok, msg = request_service.set_status(req, ngo, status)
    flash(msg, "success" if ok else "danger")
    return redirect(url_for("requests.ngo_list"))


@request_bp.route("/<int:request_id>/fulfilled", methods=["POST"])
@role_required(Role.NGO)
def fulfilled(request_id):
    return _change(request_id, RequestStatus.FULFILLED)


@request_bp.route("/<int:request_id>/cancel", methods=["POST"])
@role_required(Role.NGO)
def cancel(request_id):
    return _change(request_id, RequestStatus.CANCELLED)


@request_bp.route("/open")
@role_required(Role.DONOR)
def donor_view():
    page = request.args.get("page", 1, type=int)
    pagination = (request_service.open_requests_query()
                  .order_by(FoodRequest.required_by, FoodRequest.id)
                  .paginate(page=page, per_page=10, error_out=False))
    return render_template("requests/list.html", pagination=pagination, mode="donor",
                           title="NGO food requests")


@request_bp.route("/all")
@role_required(Role.ADMIN)
def admin_list():
    page = request.args.get("page", 1, type=int)
    pagination = (FoodRequest.query.order_by(FoodRequest.created_at.desc())
                  .paginate(page=page, per_page=10, error_out=False))
    return render_template("requests/list.html", pagination=pagination, mode="admin",
                           title="All food requests")