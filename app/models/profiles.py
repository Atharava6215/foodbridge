"""Donor and beneficiary profiles.

Privacy: beneficiaries store only a display name / code. No phone, address or ID numbers.
user_id is nullable because some beneficiaries have no smartphone and are
represented by NGO staff on a shared device.
"""
from app.extensions import db
from app.models.user import utcnow


class DonorProfile(db.Model):
    __tablename__ = "donor_profiles"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"),
                        unique=True, nullable=False)
    donor_type = db.Column(db.String(30), nullable=False, default="individual")
    phone = db.Column(db.String(20))
    address = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    user = db.relationship("User", back_populates="donor_profile")


class BeneficiaryProfile(db.Model):
    __tablename__ = "beneficiary_profiles"
    __table_args__ = (
        db.UniqueConstraint("ngo_id", "code", name="uq_beneficiary_ngo_code"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"),
                        unique=True, nullable=True)
    ngo_id = db.Column(db.Integer, db.ForeignKey("ngos.id", ondelete="CASCADE"),
                       nullable=False, index=True)
    display_name = db.Column(db.String(100), nullable=False)
    code = db.Column(db.String(30), nullable=False)
    has_device = db.Column(db.Boolean, nullable=False, default=False)
    dietary_notes = db.Column(db.String(255))
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    user = db.relationship("User", back_populates="beneficiary_profile")
    ngo = db.relationship("Ngo", back_populates="beneficiaries")