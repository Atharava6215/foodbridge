from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.decorators import role_required
from app.extensions import db
from app.models import MealFeedback, Menu, MenuStatus, Role, SpiceLevel
from app.services import feedback_service, vote_service
user_bp = Blueprint("user", __name__, url_prefix="/user")


@user_bp.route("/donor")
@role_required(Role.DONOR)
def donor_dashboard():
    return render_template("user/donor_dashboard.html")


def _profile():
    p = current_user.beneficiary_profile
    if p is None or not p.is_active:
        abort(403)
    return p


@user_bp.route("/beneficiary")
@role_required(Role.BENEFICIARY)
def beneficiary_dashboard():
    p = _profile()
    open_menus = (Menu.query.filter_by(ngo_id=p.ngo_id, status=MenuStatus.VOTING_OPEN)
                  .order_by(Menu.voting_end).all())
    items = [{"menu": m, "open": vote_service.voting_is_open(m),
              "voted": vote_service.has_voted(m.id, p.id)} for m in open_menus]
    finals = (Menu.query.filter_by(ngo_id=p.ngo_id, status=MenuStatus.FINALIZED)
              .order_by(Menu.menu_date.desc()).limit(5).all())
    return render_template("user/beneficiary_dashboard.html", items=items, finals=finals)


@user_bp.route("/beneficiary/menus/<int:menu_id>/vote", methods=["GET", "POST"])
@role_required(Role.BENEFICIARY)
def vote(menu_id):
    p = _profile()
    menu = db.session.get(Menu, menu_id)
    if menu is None or menu.ngo_id != p.ngo_id:
        abort(404)
    if request.method == "POST":
        ok, msg = vote_service.cast_vote(menu, p, request.form.get("option_id", type=int),
                                         request.form.get("spice_level"))
        flash(msg, "success" if ok else "danger")
        if ok:
            return redirect(url_for("user.beneficiary_dashboard"))
        return redirect(url_for("user.vote", menu_id=menu_id))
    return render_template("user/vote.html", menu=menu,
                           voted=vote_service.has_voted(menu.id, p.id),
                           is_open=vote_service.voting_is_open(menu),
                           spice_levels=SpiceLevel.ALL)

@user_bp.route("/beneficiary/feedback")
@role_required(Role.BENEFICIARY)
def feedback():
    p = _profile()
    given = {f.menu_id for f in MealFeedback.query.filter_by(beneficiary_id=p.id).all()}
    finals = (Menu.query.filter_by(ngo_id=p.ngo_id, status=MenuStatus.FINALIZED)
              .order_by(Menu.menu_date.desc()).limit(10).all())
    pending = [m for m in finals if m.id not in given]
    return render_template("user/feedback.html", pending=pending)


@user_bp.route("/beneficiary/menus/<int:menu_id>/feedback", methods=["POST"])
@role_required(Role.BENEFICIARY)
def feedback_submit(menu_id):
    p = _profile()
    menu = db.session.get(Menu, menu_id)
    if menu is None or menu.ngo_id != p.ngo_id:
        abort(404)
    ok, msg = feedback_service.submit_feedback(
        menu, p, request.form.get("rating", type=int), request.form.get("taste"),
        request.form.get("spice"), request.form.get("quantity"), request.form.get("comment"))
    flash(msg, "success" if ok else "danger")
    return redirect(url_for("user.feedback"))