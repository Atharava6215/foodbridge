"""Food categories, donations (with food-safety fields) and donation images."""
from app.extensions import db
from app.models.user import utcnow


class DonationStatus:
    PENDING = "Pending"
    ACCEPTED = "Accepted"
    REJECTED = "Rejected"
    READY_FOR_PICKUP = "Ready for Pickup"
    COLLECTED = "Collected"
    COMPLETED = "Completed"
    CANCELLED = "Cancelled"
    EXPIRED = "Expired"
    ALL = (PENDING, ACCEPTED, REJECTED, READY_FOR_PICKUP,
           COLLECTED, COMPLETED, CANCELLED, EXPIRED)


class FoodCategory(db.Model):
    __tablename__ = "food_categories"
    __table_args__ = (
        db.CheckConstraint("kind IN ('donation','request','both')",
                           name="ck_food_categories_kind"),
    )

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), unique=True, nullable=False)
    kind = db.Column(db.String(20), nullable=False, default="both")
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    def __repr__(self):
        return f"<FoodCategory {self.name}>"


class Donation(db.Model):
    __tablename__ = "donations"
    __table_args__ = (
        db.CheckConstraint(
            "status IN ('Pending','Accepted','Rejected','Ready for Pickup',"
            "'Collected','Completed','Cancelled','Expired')",
            name="ck_donations_status",
        ),
        db.CheckConstraint("quantity > 0", name="ck_donations_quantity_positive"),
        db.CheckConstraint("pickup_deadline > prepared_at",
                           name="ck_donations_deadline_after_prep"),
        db.CheckConstraint("pickup_to > pickup_from",
                           name="ck_donations_window_valid"),
        db.Index("ix_donations_status_deadline", "status", "pickup_deadline"),
    )

    id = db.Column(db.Integer, primary_key=True)
    donor_id = db.Column(db.Integer, db.ForeignKey("donor_profiles.id"),
                         nullable=False, index=True)
    ngo_id = db.Column(db.Integer, db.ForeignKey("ngos.id"), nullable=True, index=True)
    category_id = db.Column(db.Integer, db.ForeignKey("food_categories.id"),
                            nullable=False)

    food_name = db.Column(db.String(120), nullable=False)
    food_type = db.Column(db.String(30), nullable=False)       # e.g. veg / non-veg
    quantity = db.Column(db.Numeric(10, 2), nullable=False)
    unit = db.Column(db.String(20), nullable=False)             # e.g. kg, plates

    # Food-safety fields
    prepared_at = db.Column(db.DateTime, nullable=False)
    pickup_deadline = db.Column(db.DateTime, nullable=False)
    storage_condition = db.Column(db.String(120), nullable=False)
    allergen_info = db.Column(db.String(255))
    packaging_info = db.Column(db.String(255))

    # Pickup details (shown only to the donor, the accepting NGO and admin)
    pickup_address = db.Column(db.String(255), nullable=False)
    pickup_from = db.Column(db.DateTime, nullable=False)
    pickup_to = db.Column(db.DateTime, nullable=False)

    status = db.Column(db.String(20), nullable=False,
                       default=DonationStatus.PENDING)
    rejection_reason = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    donor = db.relationship("DonorProfile", backref="donations")
    ngo = db.relationship("Ngo", backref="accepted_donations")
    category = db.relationship("FoodCategory")
    images = db.relationship("DonationImage", back_populates="donation",
                             cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Donation {self.id} {self.food_name} [{self.status}]>"


class DonationImage(db.Model):
    __tablename__ = "donation_images"

    id = db.Column(db.Integer, primary_key=True)
    donation_id = db.Column(db.Integer,
                            db.ForeignKey("donations.id", ondelete="CASCADE"),
                            nullable=False, index=True)
    stored_filename = db.Column(db.String(255), nullable=False)    # safe random name
    original_filename = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    donation = db.relationship("Donation", back_populates="images")