from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.decorators import role_required
from app.forms.wastage_forms import WastageForm
from app.models import ApprovalStatus, FoodWastage, Role
from app.services import wastage_service

wastage_bp = Blueprint("wastage", __name__, url_prefix="/wastage")


def _ngo():
    ngo = current_user.ngo
    if ngo is None or ngo.approval_status != ApprovalStatus.APPROVED:
        abort(403)
    return ngo


@wastage_bp.route("/", methods=["GET", "POST"])
@role_required(Role.NGO)
def index():
    ngo = _ngo()
    form = WastageForm()
    if form.validate_on_submit():
        wastage_service.add_record(
            ngo, form.record_date.data, form.meal_name.data, form.meals_prepared.data,
            form.meals_served.data, form.leftover_qty.data or 0, form.discarded_qty.data or 0,
            form.unit.data, form.reason.data)
        flash("Record saved.", "success")
        return redirect(url_for("wastage.index"))
    page = request.args.get("page", 1, type=int)
    pagination = (FoodWastage.query.filter_by(ngo_id=ngo.id)
                  .order_by(FoodWastage.record_date.desc(), FoodWastage.id.desc())
                  .paginate(page=page, per_page=10, error_out=False))
    s = wastage_service.summary(ngo)
    chart = {"days": list(s["daily"].keys()),
             "prepared": [v["prepared"] for v in s["daily"].values()],
             "served": [v["served"] for v in s["daily"].values()],
             "leftover": [v["leftover"] for v in s["daily"].values()],
             "months": list(s["monthly"].keys()),
             "unserved": list(s["monthly"].values()),
             "demand_days": list(s["demand"].keys()),
             "demand": list(s["demand"].values())}
    return render_template("wastage/index.html", form=form, pagination=pagination,
                           s=s, chart=chart)