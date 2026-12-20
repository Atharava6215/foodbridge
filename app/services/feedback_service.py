"""Meal feedback. One entry per beneficiary per menu (also a DB UNIQUE constraint)."""
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import MealFeedback, MenuStatus

TASTE = ("good", "average", "poor")
SPICE = ("too_mild", "just_right", "too_spicy")
QUANTITY = ("too_little", "enough", "too_much")


def submit_feedback(menu, beneficiary, rating, taste, spice, quantity, comment):
    if beneficiary is None or beneficiary.ngo_id != menu.ngo_id:
        return False, "Menu not found."
    if menu.status != MenuStatus.FINALIZED:
        return False, "Feedback opens after the final menu is recorded."
    if rating not in (1, 2, 3, 4, 5):
        return False, "Please give a rating from 1 to 5."
    if taste not in TASTE or spice not in SPICE or quantity not in QUANTITY:
        return False, "Please answer all questions."
    if MealFeedback.query.filter_by(menu_id=menu.id, beneficiary_id=beneficiary.id).first():
        return False, "You have already given feedback for this meal."
    try:
        db.session.add(MealFeedback(menu_id=menu.id, beneficiary_id=beneficiary.id,
                                    rating=rating, taste=taste, spice=spice,
                                    quantity=quantity,
                                    comment=(comment or "").strip()[:500] or None))
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return False, "You have already given feedback for this meal."
    return True, "Thank you for your feedback."


def feedback_summary(menu):
    """Returns dict with count, average and distributions."""
    q = MealFeedback.query.filter_by(menu_id=menu.id)
    count = q.count()
    avg = db.session.query(func.avg(MealFeedback.rating)).filter(
        MealFeedback.menu_id == menu.id).scalar()

    def dist(column, keys):
        got = dict(db.session.query(column, func.count(MealFeedback.id))
                   .filter(MealFeedback.menu_id == menu.id).group_by(column).all())
        return [got.get(k, 0) for k in keys]

    return {"count": count, "average": round(float(avg), 2) if avg else 0,
            "ratings": dist(MealFeedback.rating, (1, 2, 3, 4, 5)),
            "taste": dist(MealFeedback.taste, TASTE),
            "spice": dist(MealFeedback.spice, SPICE),
            "quantity": dist(MealFeedback.quantity, QUANTITY)}