"""Donation workflow. Every status change runs in one transaction.

Status flow:
Pending -> Accepted | Rejected | Cancelled | Expired
Accepted -> Ready for Pickup | Cancelled | Expired
Ready for Pickup -> Collected | Expired
Collected -> Completed

Times are treated as local server time (same as menu voting).
This is a workflow rule set, NOT a food-safety certification.
"""
from datetime import timedelta

from app.extensions import db
from app.models import (Donation, DonationImage, DonationStatus as S,
                        FoodCategory, Notification)
from app.services.audit_service import log_action
from app.services.menu_service import now_local

COOKED_CATEGORY = "Cooked food"
COOKED_MAX_HOURS = 4          # change this after checking local food-safety guidance
ACTIVE_STATUSES = (S.PENDING, S.ACCEPTED, S.READY_FOR_PICKUP)

DEFAULT_CATEGORIES = [("Cooked food", "both"), ("Packaged food", "donation"),
                      ("Raw food materials", "both"), ("Grains", "both"),
                      ("Vegetables", "both"), ("Fruits", "both"),
                      ("Other essentials", "both")]


def ensure_default_categories():
    if FoodCategory.query.count() == 0:
        for name, kind in DEFAULT_CATEGORIES:
            db.session.add(FoodCategory(name=name, kind=kind))
        db.session.commit()


def donation_categories():
    return (FoodCategory.query
            .filter(FoodCategory.is_active.is_(True), FoodCategory.kind.in_(("donation", "both")))
            .order_by(FoodCategory.name).all())


def validate_times(prepared_at, deadline, pickup_from, pickup_to, category_name):
    """Returns a list of (field_name, message). Empty list means valid."""
    now = now_local()
    errors = []
    if prepared_at > now:
        errors.append(("prepared_at", "Preparation time cannot be in the future."))
    if deadline <= now:
        errors.append(("pickup_deadline", "Pickup deadline must be in the future. Expired food cannot be listed."))
    if deadline <= prepared_at:
        errors.append(("pickup_deadline", "Pickup deadline must be after the preparation time."))
    if pickup_to <= pickup_from:
        errors.append(("pickup_to", "Pickup window end must be after its start."))
    if pickup_to > deadline:
        errors.append(("pickup_to", "Pickup window must end on or before the pickup deadline."))
    if pickup_to <= now:
        errors.append(("pickup_to", "The pickup window has already ended."))
    if category_name == COOKED_CATEGORY and deadline - prepared_at > timedelta(hours=COOKED_MAX_HOURS):
        errors.append(("pickup_deadline",
                       f"Cooked food must be picked up within {COOKED_MAX_HOURS} hours of preparation."))
    return errors


def create_donation(donor, category_id, fields, image=None):
    d = Donation(donor_id=donor.id, category_id=category_id, status=S.PENDING, **fields)
    if image:
        d.images.append(DonationImage(stored_filename=image[0], original_filename=image[1]))
    db.session.add(d)
    db.session.flush()
    log_action("donation_created", "donation", d.id, d.food_name)
    db.session.commit()
    return d


def expire_overdue():
    """Mark active donations whose pickup deadline has passed as Expired."""
    n = (Donation.query
         .filter(Donation.status.in_(ACTIVE_STATUSES), Donation.pickup_deadline < now_local())
         .update({"status": S.EXPIRED}, synchronize_session=False))
    if n:
        db.session.commit()
    return n


# ---------- helpers ----------
def _locked(donation_id):
    """Load the row and lock it until commit/rollback (prevents double accept)."""
    return (db.session.query(Donation).filter(Donation.id == donation_id)
            .populate_existing().with_for_update().first())


def _overdue(d):
    return d.pickup_deadline < now_local()


def _expire(d):
    d.status = S.EXPIRED
    db.session.commit()
    return False, "This donation has expired."


def _move(d, new_status, action, notify_user_id=None, message=None, detail=None):
    d.status = new_status
    log_action(action, "donation", d.id, detail)
    if notify_user_id and message:
        db.session.add(Notification(user_id=notify_user_id, message=message[:255]))
    db.session.commit()


def _refuse(message):
    db.session.rollback()   # release the lock
    return False, message


# ---------- NGO actions ----------
def accept(donation_id, ngo):
    d = _locked(donation_id)
    if d is None:
        return _refuse("Donation not found.")
    if d.status == S.PENDING and _overdue(d):
        return _expire(d)
    if d.status != S.PENDING:
        return _refuse("This donation is no longer available.")
    d.ngo_id = ngo.id
    _move(d, S.ACCEPTED, "donation_accepted", d.donor.user_id,
          f"Your donation '{d.food_name}' was accepted by {ngo.org_name}.", ngo.org_name)
    return True, "Donation accepted. Pickup details are now visible."


def reject(donation_id, ngo, reason):
    reason = (reason or "").strip()[:255]
    d = _locked(donation_id)
    if d is None:
        return _refuse("Donation not found.")
    if not reason:
        return _refuse("Please enter a reason for rejection.")
    if d.status == S.PENDING and _overdue(d):
        return _expire(d)
    if d.status != S.PENDING:
        return _refuse("This donation is no longer available.")
    d.ngo_id = ngo.id
    d.rejection_reason = reason
    _move(d, S.REJECTED, "donation_rejected", d.donor.user_id,
          f"Your donation '{d.food_name}' was not accepted: {reason}", reason)
    return True, "Donation rejected."


def mark_collected(donation_id, ngo):
    d = _locked(donation_id)
    if d is None or d.ngo_id != ngo.id:
        return _refuse("Donation not found.")
    if d.status != S.READY_FOR_PICKUP:
        return _refuse("Only a donation that is Ready for Pickup can be marked Collected.")
    _move(d, S.COLLECTED, "donation_collected")
    return True, "Marked as collected."


def mark_completed(donation_id, ngo):
    d = _locked(donation_id)
    if d is None or d.ngo_id != ngo.id:
        return _refuse("Donation not found.")
    if d.status != S.COLLECTED:
        return _refuse("Only a collected donation can be completed.")
    _move(d, S.COMPLETED, "donation_completed", d.donor.user_id,
          f"Your donation '{d.food_name}' is completed. Thank you.")
    return True, "Donation completed."


# ---------- Donor actions ----------
def cancel(donation_id, donor):
    d = _locked(donation_id)
    if d is None or d.donor_id != donor.id:
        return _refuse("Donation not found.")
    if d.status not in (S.PENDING, S.ACCEPTED):
        return _refuse("This donation can no longer be cancelled.")
    ngo_user = d.ngo.user_id if d.ngo_id else None
    _move(d, S.CANCELLED, "donation_cancelled", ngo_user,
          f"The donation '{d.food_name}' was cancelled by the donor.")
    return True, "Donation cancelled."


def mark_ready(donation_id, donor):
    d = _locked(donation_id)
    if d is None or d.donor_id != donor.id:
        return _refuse("Donation not found.")
    if d.status != S.ACCEPTED:
        return _refuse("Only an accepted donation can be marked ready.")
    if _overdue(d):
        return _expire(d)
    _move(d, S.READY_FOR_PICKUP, "donation_ready", d.ngo.user_id,
          f"The donation '{d.food_name}' is ready for pickup.")
    return True, "Marked as ready for pickup."