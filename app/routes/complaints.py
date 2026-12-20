from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.decorators import role_required
from app.extensions import db
from app.forms.complaint_forms import ComplaintForm
from app.models import Complaint, Role
from app.services.audit_service import log_action

complaints_bp = Blueprint("complaints", __name__, url_prefix="/complaints")

FILERS = (Role.DONOR, Role.NGO, Role.BENEFICIARY)


@complaints_bp.route("/new", methods=["GET", "POST"])
@role_required(*FILERS)
def new():
    form = ComplaintForm()
    if form.validate_on_submit():
        c = Complaint(user_id=current_user.id, subject=form.subject.data.strip(),
                      body=form.body.data.strip())
        db.session.add(c)
        db.session.flush()
        log_action("complaint_filed", "complaint", c.id, c.subject)
        db.session.commit()
        flash("Your complaint was sent to the admin.", "success")
        return redirect(url_for("complaints.mine"))
    return render_template("complaints/form.html", form=form)


@complaints_bp.route("/mine")
@role_required(*FILERS)
def mine():
    page = request.args.get("page", 1, type=int)
    pagination = (Complaint.query.filter_by(user_id=current_user.id)
                  .order_by(Complaint.created_at.desc(), Complaint.id.desc())
                  .paginate(page=page, per_page=10, error_out=False))
    return render_template("complaints/mine.html", pagination=pagination)