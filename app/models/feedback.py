"""Meal feedback: 1-5 stars plus taste, spice and quantity feedback."""
from app.extensions import db
from app.models.user import utcnow


class MealFeedback(db.Model):
    __tablename__ = "meal_feedback"
    __table_args__ = (
        db.UniqueConstraint("menu_id", "beneficiary_id", name="uq_feedback_menu_beneficiary"),
        db.CheckConstraint("rating BETWEEN 1 AND 5", name="ck_feedback_rating"),
        db.CheckConstraint("taste IN ('good','average','poor')", name="ck_feedback_taste"),
        db.CheckConstraint("spice IN ('too_mild','just_right','too_spicy')",
                           name="ck_feedback_spice"),
        db.CheckConstraint("quantity IN ('too_little','enough','too_much')",
                           name="ck_feedback_quantity"),
        db.CheckConstraint("entry_mode IN ('SELF','STAFF_ASSISTED')",
                           name="ck_feedback_entry_mode"),
    )

    id = db.Column(db.Integer, primary_key=True)
    menu_id = db.Column(db.Integer, db.ForeignKey("menus.id", ondelete="CASCADE"),
                        nullable=False, index=True)
    beneficiary_id = db.Column(db.Integer,
                               db.ForeignKey("beneficiary_profiles.id", ondelete="CASCADE"),
                               nullable=False)
    rating = db.Column(db.Integer, nullable=False)
    taste = db.Column(db.String(20), nullable=False)
    spice = db.Column(db.String(20), nullable=False)
    quantity = db.Column(db.String(20), nullable=False)
    comment = db.Column(db.String(500))
    entry_mode = db.Column(db.String(20), nullable=False, default="SELF")
    entered_by = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"),
                           nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    menu = db.relationship("Menu", backref="feedback")
    beneficiary = db.relationship("BeneficiaryProfile", backref="feedback")
    staff_user = db.relationship("User", foreign_keys=[entered_by])