"""NGO organisation details. An NGO user stays 'pending' until an admin approves."""
from app.extensions import db
from app.models.user import utcnow


class ApprovalStatus:
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class Ngo(db.Model):
    __tablename__ = "ngos"
    __table_args__ = (
        db.CheckConstraint(
            "approval_status IN ('pending','approved','rejected')",
            name="ck_ngos_approval_status",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"),
                        unique=True, nullable=False)
    org_name = db.Column(db.String(150), nullable=False)
    registration_no = db.Column(db.String(60))
    address = db.Column(db.String(255))
    city = db.Column(db.String(80))
    phone = db.Column(db.String(20))
    approval_status = db.Column(db.String(20), nullable=False,
                                default=ApprovalStatus.PENDING, index=True)
    reviewed_by = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at = db.Column(db.DateTime)
    rejection_reason = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    user = db.relationship("User", back_populates="ngo", foreign_keys=[user_id])
    reviewer = db.relationship("User", foreign_keys=[reviewed_by])
    beneficiaries = db.relationship("BeneficiaryProfile", back_populates="ngo")

    def __repr__(self):
        return f"<Ngo {self.org_name} [{self.approval_status}]>"