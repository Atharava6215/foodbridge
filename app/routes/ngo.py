import uuid

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.decorators import role_required
from app.extensions import db
from app.forms.menu_forms import MenuForm
from app.models import (ApprovalStatus, BeneficiaryProfile, MealFeedback, Menu, Role,
                        SpiceLevel, Vote)
from app.services import feedback_service, menu_service, vote_service
from app.services.audit_service import log_action

ngo_bp = Blueprint("ngo", __name__, url_prefix="/ngo")


def current_ngo():
    """The logged-in NGO, only while it is still approved."""
    ngo = current_user.ngo
    if ngo is None or ngo.approval_status != ApprovalStatus.APPROVED:
        abort(403)
    return ngo


def own_menu(menu_id):
    """Load a menu only if it belongs to the logged-in NGO (else 404)."""
    ngo = current_ngo()
    menu = db.session.get(Menu, menu_id)
    if menu is None or menu.ngo_id != ngo.id:
        abort(404)
    return menu


@ngo_bp.route("/")
@role_required(Role.NGO)
def dashboard():
    current_ngo()
    return render_template("ngo/dashboard.html")


@ngo_bp.route("/menus")
@role_required(Role.NGO)
def menus():
    ngo = current_ngo()
    page = request.args.get("page", 1, type=int)
    pagination = (Menu.query.filter_by(ngo_id=ngo.id)
                  .order_by(Menu.menu_date.desc(), Menu.id.desc())
                  .paginate(page=page, per_page=10, error_out=False))
    return render_template("ngo/menus.html", pagination=pagination)


@ngo_bp.route("/menus/new", methods=["GET", "POST"])
@role_required(Role.NGO)
def menu_new():
    ngo = current_ngo()
    form = MenuForm()
    if form.validate_on_submit():
        menu = menu_service.create_menu(
            ngo, form.title.data, form.menu_date.data, form.meal_type.data,
            form.poll_question.data, form.voting_start.data, form.voting_end.data,
            form.option_list())
        flash("Menu saved as draft. Open the poll when you are ready.", "success")
        return redirect(url_for("ngo.menu_detail", menu_id=menu.id))
    return render_template("ngo/menu_form.html", form=form)


@ngo_bp.route("/menus/<int:menu_id>")
@role_required(Role.NGO)
def menu_detail(menu_id):
    menu = own_menu(menu_id)
    rows, total = menu_service.poll_results(menu)
    spice_rows, spice_total = vote_service.spice_results(menu)
    chart = {"labels": [r["option"].name for r in rows],
             "votes": [r["votes"] for r in rows],
             "spice_labels": [s["level"] for s in spice_rows],
             "spice_votes": [s["votes"] for s in spice_rows]}
    return render_template("ngo/menu_detail.html", menu=menu, rows=rows, total=total,
                           spice_rows=spice_rows, spice_total=spice_total, chart=chart,
                           staff_count=vote_service.staff_assisted_count(menu))


def _result_flash(result):
    ok, message = result
    flash(message, "success" if ok else "danger")


@ngo_bp.route("/menus/<int:menu_id>/open", methods=["POST"])
@role_required(Role.NGO)
def menu_open(menu_id):
    _result_flash(menu_service.open_poll(own_menu(menu_id)))
    return redirect(url_for("ngo.menu_detail", menu_id=menu_id))


@ngo_bp.route("/menus/<int:menu_id>/close", methods=["POST"])
@role_required(Role.NGO)
def menu_close(menu_id):
    _result_flash(menu_service.close_poll(own_menu(menu_id)))
    return redirect(url_for("ngo.menu_detail", menu_id=menu_id))


@ngo_bp.route("/menus/<int:menu_id>/finalize", methods=["POST"])
@role_required(Role.NGO)
def menu_finalize(menu_id):
    menu = own_menu(menu_id)
    option_id = request.form.get("option_id", type=int)
    _result_flash(menu_service.finalize_menu(menu, option_id, request.form.get("note")))
    return redirect(url_for("ngo.menu_detail", menu_id=menu_id))


@ngo_bp.route("/beneficiaries", methods=["GET", "POST"])
@role_required(Role.NGO)
def beneficiaries():
    ngo = current_ngo()
    if request.method == "POST":
        name = (request.form.get("display_name") or "").strip()
        notes = (request.form.get("dietary_notes") or "").strip()[:255]
        if not (2 <= len(name) <= 100):
            flash("Enter a name or nickname (2 to 100 characters).", "danger")
        else:
            person = BeneficiaryProfile(ngo_id=ngo.id, display_name=name,
                                        code=uuid.uuid4().hex[:12], has_device=False,
                                        dietary_notes=notes or None)
            db.session.add(person)
            db.session.flush()
            person.code = f"B{person.id}"
            log_action("beneficiary_added", "beneficiary", person.id)
            db.session.commit()
            flash(f"{name} added (code {person.code}).", "success")
        return redirect(url_for("ngo.beneficiaries"))
    people = (BeneficiaryProfile.query.filter_by(ngo_id=ngo.id, is_active=True)
              .order_by(BeneficiaryProfile.display_name).all())
    return render_template("ngo/beneficiaries.html", people=people)


@ngo_bp.route("/menus/<int:menu_id>/assist", methods=["GET", "POST"])
@role_required(Role.NGO)
def menu_assist(menu_id):
    """Staff-assisted voting on a shared device for people without a phone."""
    menu = own_menu(menu_id)
    if request.method == "POST":
        bid = request.form.get("beneficiary_id", type=int)
        person = db.session.get(BeneficiaryProfile, bid) if bid else None
        if person is None or person.ngo_id != menu.ngo_id:
            abort(404)
        ok, msg = vote_service.cast_vote(
            menu, person, request.form.get("option_id", type=int),
            request.form.get("spice_level"), entered_by_user=current_user)
        flash(msg, "success" if ok else "danger")
        return redirect(url_for("ngo.menu_assist", menu_id=menu.id))
    people = (BeneficiaryProfile.query.filter_by(ngo_id=menu.ngo_id, is_active=True)
              .order_by(BeneficiaryProfile.display_name).all())
    voted_ids = {v.beneficiary_id for v in Vote.query.filter_by(menu_id=menu.id).all()}
    return render_template("ngo/assist.html", menu=menu, people=people,
                           voted_ids=voted_ids, is_open=vote_service.voting_is_open(menu),
                           spice_levels=SpiceLevel.ALL)


@ngo_bp.route("/feedback")
@role_required(Role.NGO)
def feedback():
    ngo = current_ngo()
    menus = (Menu.query.filter_by(ngo_id=ngo.id, status="finalized")
             .order_by(Menu.menu_date.desc()).limit(10).all())
    items = []
    for m in menus:
        comments = [f.comment for f in MealFeedback.query.filter_by(menu_id=m.id).all()
                    if f.comment][:10]
        items.append({"menu": m, "s": feedback_service.feedback_summary(m),
                      "comments": comments})
    return render_template("ngo/feedback.html", items=items)