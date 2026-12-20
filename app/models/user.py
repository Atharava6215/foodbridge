"""User model: the single login table for all four roles."""
from datetime import datetime, timezone

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Role:
    ADMIN = "admin"
    NGO = "ngo"
    DONOR = "donor"
    BENEFICIARY = "beneficiary"
    ALL = (ADMIN, NGO, DONOR, BENEFICIARY)


class User(UserMixin, db.Model):
    __tablename__ = "users"
    __table_args__ = (
        db.CheckConstraint(
            "role IN ('admin','ngo','donor','beneficiary')", name="ck_users_role"
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    full_name = db.Column(db.String(100), nullable=False)
    role = db.Column(db.String(20), nullable=False, index=True)
    is_active_account = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    ngo = db.relationship("Ngo", back_populates="user", uselist=False,
                          foreign_keys="Ngo.user_id")
    donor_profile = db.relationship("DonorProfile", back_populates="user", uselist=False)
    beneficiary_profile = db.relationship("BeneficiaryProfile", back_populates="user",
                                          uselist=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @property
    def is_active(self):
        # Flask-Login uses this: deactivated accounts cannot log in
        return self.is_active_account

    def __repr__(self):
        return f"<User {self.email} ({self.role})>"