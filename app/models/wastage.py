"""Food wastage tracker. Leftovers here are NOT treated as safe food for donation."""
from app.extensions import db
from app.models.user import utcnow


class FoodWastage(db.Model):
    __tablename__ = "food_wastage"
    __table_args__ = (
        db.CheckConstraint("meals_prepared >= 0", name="ck_wastage_prepared"),
        db.CheckConstraint("meals_served >= 0", name="ck_wastage_served_nonneg"),
        db.CheckConstraint("meals_served <= meals_prepared", name="ck_wastage_served_le_prepared"),
        db.CheckConstraint("leftover_qty >= 0", name="ck_wastage_leftover"),
        db.CheckConstraint("discarded_qty >= 0", name="ck_wastage_discarded"),
        db.Index("ix_wastage_ngo_date", "ngo_id", "record_date"),
    )

    id = db.Column(db.Integer, primary_key=True)
    ngo_id = db.Column(db.Integer, db.ForeignKey("ngos.id", ondelete="CASCADE"),
                       nullable=False)
    menu_id = db.Column(db.Integer, db.ForeignKey("menus.id", ondelete="SET NULL"),
                        nullable=True)
    record_date = db.Column(db.Date, nullable=False)
    meal_name = db.Column(db.String(120), nullable=False)
    meals_prepared = db.Column(db.Integer, nullable=False)
    meals_served = db.Column(db.Integer, nullable=False)
    leftover_qty = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    discarded_qty = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    unit = db.Column(db.String(20), nullable=False, default="kg")
    reason = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    ngo = db.relationship("Ngo", backref="wastage_records")
    menu = db.relationship("Menu", backref="wastage_records")