"""Voting rules. A vote and a spice preference are saved together in one transaction.
Duplicates are blocked here AND by the database UNIQUE(menu_id, beneficiary_id)."""
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import (EntryMode, MealPreference, MenuStatus, SpiceLevel, Vote)
from app.services.audit_service import log_action
from app.services.menu_service import now_local


def voting_is_open(menu):
    now = now_local()
    return (menu.status == MenuStatus.VOTING_OPEN
            and menu.voting_start <= now <= menu.voting_end)


def has_voted(menu_id, beneficiary_id):
    return Vote.query.filter_by(menu_id=menu_id,
                                beneficiary_id=beneficiary_id).first() is not None


def cast_vote(menu, beneficiary, option_id, spice_level, entered_by_user=None):
    """Returns (ok, message). entered_by_user is set only for staff-assisted entry."""
    if beneficiary is None or not beneficiary.is_active:
        return False, "Beneficiary not found."
    if beneficiary.ngo_id != menu.ngo_id:
        return False, "This menu does not belong to the beneficiary's NGO."
    if not voting_is_open(menu):
        return False, "Voting is not open for this menu."
    if not any(o.id == option_id for o in menu.options):
        return False, "Please choose one of the menu options."
    if spice_level not in SpiceLevel.ALL:
        return False, "Please choose a spice level."
    if has_voted(menu.id, beneficiary.id):
        return False, "A vote has already been recorded for this person."

    staff = entered_by_user is not None
    mode = EntryMode.STAFF_ASSISTED if staff else EntryMode.SELF
    staff_id = entered_by_user.id if staff else None
    try:
        vote = Vote(menu_id=menu.id, option_id=option_id, beneficiary_id=beneficiary.id,
                    entry_mode=mode, entered_by=staff_id)
        db.session.add(vote)
        db.session.add(MealPreference(menu_id=menu.id, beneficiary_id=beneficiary.id,
                                      spice_level=spice_level, entry_mode=mode,
                                      entered_by=staff_id))
        db.session.flush()
        if staff:
            log_action("vote_staff_assisted", "vote", vote.id,
                       f"menu={menu.id} beneficiary={beneficiary.id}")
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return False, "A vote has already been recorded for this person."
    return True, "Vote recorded. Thank you."


def spice_results(menu):
    counts = dict(
        db.session.query(MealPreference.spice_level, func.count(MealPreference.id))
        .filter(MealPreference.menu_id == menu.id)
        .group_by(MealPreference.spice_level).all())
    total = sum(counts.values())
    rows = [{"level": lvl, "votes": counts.get(lvl, 0),
             "percent": round(counts.get(lvl, 0) * 100 / total, 1) if total else 0.0}
            for lvl in SpiceLevel.ALL]
    return rows, total


def staff_assisted_count(menu):
    return Vote.query.filter_by(menu_id=menu.id,
                                entry_mode=EntryMode.STAFF_ASSISTED).count()