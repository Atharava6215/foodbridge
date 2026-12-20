"""Food requests posted by NGOs."""
from app.extensions import db
from app.models.user import utcnow


class RequestPriority:
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


class RequestStatus:
    OPEN = "open"
    FULFILLED = "fulfilled"
    CANCELLED = "cancelled"
    CLOSED = "closed"


class FoodRequest(db.Model):
    __tablename__ = "food_requests"
    __table_args__ = (
        db.CheckConstraint("priority IN ('low','medium','high','urgent')",
                           name="ck_food_requests_priority"),
        db.CheckConstraint("status IN ('open','fulfilled','cancelled','closed')",
                           name="ck_food_requests_status"),
        db.CheckConstraint("quantity > 0", name="ck_food_requests_quantity_positive"),
        db.Index("ix_food_requests_status_required", "status", "required_by"),
    )

    id = db.Column(db.Integer, primary_key=True)
    ngo_id = db.Column(db.Integer, db.ForeignKey("ngos.id", ondelete="CASCADE"),
                       nullable=False, index=True)
    category_id = db.Column(db.Integer, db.ForeignKey("food_categories.id"),
                            nullable=False)
    item_name = db.Column(db.String(120), nullable=False)
    quantity = db.Column(db.Numeric(10, 2), nullable=False)
    unit = db.Column(db.String(20), nullable=False)
    priority = db.Column(db.String(10), nullable=False, default=RequestPriority.MEDIUM)
    required_by = db.Column(db.Date, nullable=False)
    notes = db.Column(db.String(500))
    status = db.Column(db.String(20), nullable=False, default=RequestStatus.OPEN)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    ngo = db.relationship("Ngo", backref="food_requests")
    category = db.relationship("FoodCategory")

    def __repr__(self):
        return f"<FoodRequest {self.id} {self.item_name} [{self.status}]>"