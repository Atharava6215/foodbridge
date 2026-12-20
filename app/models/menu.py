"""Menus (one poll per menu) and their options."""
from app.extensions import db
from app.models.user import utcnow


class MenuStatus:
    DRAFT = "draft"
    VOTING_OPEN = "voting_open"
    CLOSED = "closed"
    FINALIZED = "finalized"


class Menu(db.Model):
    __tablename__ = "menus"
    __table_args__ = (
        db.CheckConstraint(
            "status IN ('draft','voting_open','closed','finalized')",
            name="ck_menus_status",
        ),
        db.CheckConstraint(
            "meal_type IN ('breakfast','lunch','dinner','snack')",
            name="ck_menus_meal_type",
        ),
        db.CheckConstraint("voting_end > voting_start", name="ck_menus_voting_window"),
        db.Index("ix_menus_ngo_date", "ngo_id", "menu_date"),
    )

    id = db.Column(db.Integer, primary_key=True)
    ngo_id = db.Column(db.Integer, db.ForeignKey("ngos.id", ondelete="CASCADE"),
                       nullable=False)
    title = db.Column(db.String(150), nullable=False)
    menu_date = db.Column(db.Date, nullable=False)
    meal_type = db.Column(db.String(20), nullable=False, default="lunch")
    poll_question = db.Column(db.String(255), nullable=False,
                              default="What should tomorrow's menu be?")
    voting_start = db.Column(db.DateTime, nullable=False)
    voting_end = db.Column(db.DateTime, nullable=False)
    status = db.Column(db.String(20), nullable=False, default=MenuStatus.DRAFT)
    # Final menu chosen by the NGO. The vote is only a preference indicator.
    final_option_id = db.Column(
        db.Integer,
        db.ForeignKey("menu_options.id", ondelete="SET NULL", use_alter=True,
                      name="fk_menus_final_option"),
        nullable=True,
    )
    final_note = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    ngo = db.relationship("Ngo", backref="menus")
    options = db.relationship("MenuOption", back_populates="menu",
                              foreign_keys="MenuOption.menu_id",
                              cascade="all, delete-orphan")
    final_option = db.relationship("MenuOption", foreign_keys=[final_option_id],
                                   post_update=True)

    def __repr__(self):
        return f"<Menu {self.id} {self.title} [{self.status}]>"


class MenuOption(db.Model):
    __tablename__ = "menu_options"

    id = db.Column(db.Integer, primary_key=True)
    menu_id = db.Column(db.Integer, db.ForeignKey("menus.id", ondelete="CASCADE"),
                        nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    description = db.Column(db.String(255))
    allergens = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    menu = db.relationship("Menu", back_populates="options", foreign_keys=[menu_id])