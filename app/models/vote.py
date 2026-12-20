"""Votes and spice preferences.

UNIQUE(menu_id, beneficiary_id) makes duplicate votes impossible at database level.
entry_mode + entered_by record staff-assisted entries (audit trail).
"""
from app.extensions import db
from app.models.user import utcnow


class EntryMode:
    SELF = "SELF"
    STAFF_ASSISTED = "STAFF_ASSISTED"


class SpiceLevel:
    NO_SPICY = "No Spicy"
    MILD = "Mild"
    MEDIUM = "Medium"
    EXTRA_SPICY = "Extra Spicy"
    ALL = (NO_SPICY, MILD, MEDIUM, EXTRA_SPICY)


class Vote(db.Model):
    __tablename__ = "votes"
    __table_args__ = (
        db.UniqueConstraint("menu_id", "beneficiary_id", name="uq_vote_menu_beneficiary"),
        db.CheckConstraint("entry_mode IN ('SELF','STAFF_ASSISTED')",
                           name="ck_votes_entry_mode"),
    )

    id = db.Column(db.Integer, primary_key=True)
    menu_id = db.Column(db.Integer, db.ForeignKey("menus.id", ondelete="CASCADE"),
                        nullable=False, index=True)
    option_id = db.Column(db.Integer, db.ForeignKey("menu_options.id", ondelete="CASCADE"),
                          nullable=False, index=True)
    beneficiary_id = db.Column(db.Integer,
                               db.ForeignKey("beneficiary_profiles.id", ondelete="CASCADE"),
                               nullable=False)
    entry_mode = db.Column(db.String(20), nullable=False, default=EntryMode.SELF)
    entered_by = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"),
                           nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    menu = db.relationship("Menu", backref="votes")
    option = db.relationship("MenuOption", backref="votes")
    beneficiary = db.relationship("BeneficiaryProfile", backref="votes")
    staff_user = db.relationship("User", foreign_keys=[entered_by])


class MealPreference(db.Model):
    """Spice preference poll: one answer per beneficiary per menu."""
    __tablename__ = "meal_preferences"
    __table_args__ = (
        db.UniqueConstraint("menu_id", "beneficiary_id", name="uq_pref_menu_beneficiary"),
        db.CheckConstraint(
            "spice_level IN ('No Spicy','Mild','Medium','Extra Spicy')",
            name="ck_prefs_spice_level",
        ),
        db.CheckConstraint("entry_mode IN ('SELF','STAFF_ASSISTED')",
                           name="ck_prefs_entry_mode"),
    )

    id = db.Column(db.Integer, primary_key=True)
    menu_id = db.Column(db.Integer, db.ForeignKey("menus.id", ondelete="CASCADE"),
                        nullable=False, index=True)
    beneficiary_id = db.Column(db.Integer,
                               db.ForeignKey("beneficiary_profiles.id", ondelete="CASCADE"),
                               nullable=False)
    spice_level = db.Column(db.String(20), nullable=False)
    entry_mode = db.Column(db.String(20), nullable=False, default=EntryMode.SELF)
    entered_by = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"),
                           nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    menu = db.relationship("Menu", backref="preferences")
    beneficiary = db.relationship("BeneficiaryProfile", backref="preferences")
    staff_user = db.relationship("User", foreign_keys=[entered_by])