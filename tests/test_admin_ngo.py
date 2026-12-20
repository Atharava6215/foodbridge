from app.extensions import db
from app.models import ApprovalStatus, AuditLog, DonorProfile, Ngo, Notification, User
from manage import create_admin


def make_pending_ngo(app, email="n@x.com"):
    with app.app_context():
        u = User(email=email, full_name="N", role="ngo")
        u.set_password("Pass12345")
        db.session.add(u)
        db.session.flush()
        ngo = Ngo(user_id=u.id, org_name="Helping Hands", phone="9876543210",
                  approval_status=ApprovalStatus.PENDING)
        db.session.add(ngo)
        db.session.commit()
        return ngo.id


def login_admin(app, client):
    with app.app_context():
        create_admin("boss@example.com", "Boss", "StrongPass123")
    client.post("/auth/login", data={"email": "boss@example.com", "password": "StrongPass123"})


def test_admin_approves_ngo_and_logs(app, client):
    ngo_id = make_pending_ngo(app)
    login_admin(app, client)
    assert client.post(f"/admin/ngos/{ngo_id}/approve").status_code == 302
    with app.app_context():
        ngo = db.session.get(Ngo, ngo_id)
        assert ngo.approval_status == "approved" and ngo.reviewed_by is not None
        assert AuditLog.query.filter_by(action="ngo_approved").count() == 1
        assert Notification.query.filter_by(user_id=ngo.user_id).count() == 1


def test_reject_needs_reason(app, client):
    ngo_id = make_pending_ngo(app)
    login_admin(app, client)
    client.post(f"/admin/ngos/{ngo_id}/reject", data={"reason": ""})
    with app.app_context():
        assert db.session.get(Ngo, ngo_id).approval_status == "pending"
    client.post(f"/admin/ngos/{ngo_id}/reject", data={"reason": "Documents missing"})
    with app.app_context():
        ngo = db.session.get(Ngo, ngo_id)
        assert ngo.approval_status == "rejected"
        assert ngo.rejection_reason == "Documents missing"


def test_non_admin_cannot_approve(app, client):
    ngo_id = make_pending_ngo(app)
    with app.app_context():
        u = User(email="d@x.com", full_name="D", role="donor")
        u.set_password("Pass12345")
        db.session.add(u)
        db.session.flush()
        db.session.add(DonorProfile(user_id=u.id))
        db.session.commit()
    client.post("/auth/login", data={"email": "d@x.com", "password": "Pass12345"})
    assert client.post(f"/admin/ngos/{ngo_id}/approve").status_code == 403
    with app.app_context():
        assert db.session.get(Ngo, ngo_id).approval_status == "pending"


def test_approved_ngo_can_then_login(app, client):
    ngo_id = make_pending_ngo(app)
    r = client.post("/auth/login", data={"email": "n@x.com", "password": "Pass12345"})
    assert r.status_code == 403
    login_admin(app, client)
    client.post(f"/admin/ngos/{ngo_id}/approve")
    client.post("/auth/logout")
    r = client.post("/auth/login", data={"email": "n@x.com", "password": "Pass12345"})
    assert r.status_code == 302