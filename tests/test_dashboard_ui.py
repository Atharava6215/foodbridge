from app.extensions import db
from app.models import ApprovalStatus, DonorProfile, Ngo, User
from manage import create_admin


def login_admin(app, client):
    with app.app_context():
        create_admin("boss@example.com", "Boss", "StrongPass123")
    client.post("/auth/login", data={"email": "boss@example.com", "password": "StrongPass123"})


def test_admin_dashboard_shows_stat_cards(app, client):
    login_admin(app, client)
    r = client.get("/admin/")
    assert r.status_code == 200
    assert b"Pending NGO approvals" in r.data
    assert b"Total donations" in r.data
    assert b"No pending NGO registrations" in r.data


def test_admin_pending_count_is_real(app, client):
    with app.app_context():
        u = User(email="n@x.com", full_name="N", role="ngo")
        u.set_password("Pass12345")
        db.session.add(u)
        db.session.flush()
        db.session.add(Ngo(user_id=u.id, org_name="Helping Hands", phone="1",
                           approval_status=ApprovalStatus.PENDING))
        db.session.commit()
    login_admin(app, client)
    r = client.get("/admin/")
    assert b'data-stat="pending_ngos">1<' in r.data
    assert b"Helping Hands" in r.data


def test_donor_sees_sidebar(app, client):
    with app.app_context():
        u = User(email="d@x.com", full_name="D", role="donor")
        u.set_password("Pass12345")
        db.session.add(u)
        db.session.flush()
        db.session.add(DonorProfile(user_id=u.id))
        db.session.commit()
    client.post("/auth/login", data={"email": "d@x.com", "password": "Pass12345"})
    r = client.get("/user/donor")
    assert r.status_code == 200
    assert b"donor panel" in r.data
    assert b"New donation" in r.data