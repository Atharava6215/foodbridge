"""Authentication routes: register, login, logout."""
from urllib.parse import urlparse

from flask import (Blueprint, flash, redirect, render_template, request,
                   session, url_for)
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy.exc import IntegrityError

from app.extensions import db, limiter
from app.forms.auth_forms import LoginForm, RegisterForm
from app.models import (ApprovalStatus, BeneficiaryProfile, DonorProfile, Ngo,
                        Role, User)

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


def _approved_ngos():
    return (Ngo.query.filter_by(approval_status=ApprovalStatus.APPROVED)
            .order_by(Ngo.org_name).all())


def _is_safe_next(target):
    """Only allow redirects to paths on our own site (prevents open redirects)."""
    if not target:
        return False
    parsed = urlparse(target)
    return not parsed.scheme and not parsed.netloc and target.startswith("/") \
        and not target.startswith("//")


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))

    form = RegisterForm()
    form.ngo_id.choices = [(0, "-- Select --")] + [(n.id, n.org_name) for n in _approved_ngos()]

    if form.validate_on_submit():
        role = form.role.data
        try:
            user = User(email=form.email.data.strip().lower(),
                        full_name=form.full_name.data.strip(), role=role)
            user.set_password(form.password.data)
            db.session.add(user)
            db.session.flush()  # get user.id inside the same transaction

            if role == Role.DONOR:
                db.session.add(DonorProfile(user_id=user.id,
                                            phone=form.phone.data or None,
                                            address=form.address.data or None))
            elif role == Role.NGO:
                db.session.add(Ngo(user_id=user.id,
                                   org_name=form.org_name.data.strip(),
                                   registration_no=form.registration_no.data or None,
                                   address=form.address.data or None,
                                   city=form.city.data or None,
                                   phone=form.phone.data,
                                   approval_status=ApprovalStatus.PENDING))
            elif role == Role.BENEFICIARY:
                ngo = db.session.get(Ngo, form.ngo_id.data)
                if not ngo or ngo.approval_status != ApprovalStatus.APPROVED:
                    db.session.rollback()
                    flash("Selected NGO is not available.", "danger")
                    return render_template("auth/register.html", form=form)
                db.session.add(BeneficiaryProfile(
                    user_id=user.id, ngo_id=ngo.id,
                    display_name=user.full_name,
                    code=f"U{user.id}", has_device=True))
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("Could not create account. The email may already be registered.", "danger")
            return render_template("auth/register.html", form=form)

        if role == Role.NGO:
            flash("Registration received. Your NGO account is pending admin approval.", "info")
        else:
            flash("Account created. Please log in.", "success")
        return redirect(url_for("auth.login"))

    return render_template("auth/register.html", form=form)


@auth_bp.route("/login", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))

    form = LoginForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        user = User.query.filter_by(email=email).first()

        # Same message for unknown email and wrong password (no account guessing)
        if user is None or not user.check_password(form.password.data):
            flash("Invalid email or password.", "danger")
            return render_template("auth/login.html", form=form), 401

        if not user.is_active_account:
            flash("This account has been deactivated. Please contact the admin.", "danger")
            return render_template("auth/login.html", form=form), 403

        if user.role == Role.NGO:
            ngo = user.ngo
            if ngo is None or ngo.approval_status == ApprovalStatus.PENDING:
                flash("Your NGO account is pending admin approval. "
                      "You can log in after it is approved.", "warning")
                return render_template("auth/login.html", form=form), 403
            if ngo.approval_status == ApprovalStatus.REJECTED:
                flash("Your NGO registration was not approved. Please contact the admin.",
                      "danger")
                return render_template("auth/login.html", form=form), 403

        login_user(user)
        session.permanent = True
        flash(f"Welcome, {user.full_name}.", "success")

        next_url = request.args.get("next")
        if _is_safe_next(next_url):
            return redirect(next_url)
        return redirect(url_for("main.dashboard"))

    return render_template("auth/login.html", form=form)


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("main.index"))