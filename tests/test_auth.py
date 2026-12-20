from app.extensions import db
from app.models import ApprovalStatus, DonorProfile, Ngo, Role, User


def make_user(app, email, role, password="Pass12345", ngo_status=None):
    with app.app_context():
        user = User(email=email, full_name="Test User", role=role)
        user.set_password(password)
        db.session.add(user)
        db.session.flush()
        if role == Role.DONOR:
            db.session.add(DonorProfile(user_id=user.id))
        if role == Role.NGO:
            db.session.add(Ngo(user_id=user.id, org_name="Test NGO", phone="9876543210",
                               approval_status=ngo_status or ApprovalStatus.PENDING))
        db.session.commit()


def register_data(**overrides):
    data = {"role": "donor", "full_name": "Asha Patil", "email": "asha@example.com",
            "password": "Pass12345", "confirm_password": "Pass12345",
            "phone": "", "address": "", "org_name": "", "registration_no": "",
            "city": "", "ngo_id": "0"}
    data.update(overrides)
    return data


def test_register_donor_creates_user_and_profile(app, client):
    r = client.post("/auth/register", data=register_data())
    assert r.status_code == 302
    with app.app_context():
        user = User.query.filter_by(email="asha@example.com").first()
        assert user is not None and user.role == "donor"
        assert user.password_hash != "Pass12345"          # stored hashed
        assert user.donor_profile is not None


def test_register_ngo_is_pending(app, client):
    client.post("/auth/register", data=register_data(
        role="ngo", email="ngo@example.com", org_name="Helping Hands", phone="9876543210"))
    with app.app_context():
        ngo = Ngo.query.first()
        assert ngo.approval_status == ApprovalStatus.PENDING


def test_register_duplicate_email_rejected(app, client):
    client.post("/auth/register", data=register_data())
    r = client.post("/auth/register", data=register_data())
    assert r.status_code == 200
    assert b"already registered" in r.data
    with app.app_context():
        assert User.query.count() == 1


def test_register_cannot_create_admin(app, client):
    r = client.post("/auth/register", data=register_data(role="admin"))
    assert r.status_code == 200          # form rejected, not a valid choice
    with app.app_context():
        assert User.query.count() == 0


def test_login_success_and_dashboard(app, client):
    make_user(app, "d@example.com", Role.DONOR)
    r = client.post(
        "/auth/login", data={"email": "d@example.com", "password": "Pass12345"})
    assert r.status_code == 302
    assert r.headers["Location"].endswith("/dashboard")
    assert client.get("/dashboard").status_code == 302
    assert client.get("/user/donor").status_code == 200

def test_login_wrong_password(app, client):
    make_user(app, "d@example.com", Role.DONOR)
    r = client.post("/auth/login", data={"email": "d@example.com", "password": "WrongPass1"})
    assert r.status_code == 401
    assert b"Invalid email or password" in r.data


def test_dashboard_requires_login(client):
    r = client.get("/dashboard")
    assert r.status_code == 302
    assert "/auth/login" in r.headers["Location"]


def test_pending_ngo_cannot_login(app, client):
    make_user(app, "n@example.com", Role.NGO, ngo_status=ApprovalStatus.PENDING)
    r = client.post("/auth/login", data={"email": "n@example.com", "password": "Pass12345"})
    assert r.status_code == 403
    assert b"pending" in r.data


def test_approved_ngo_can_login(app, client):
    make_user(app, "n@example.com", Role.NGO, ngo_status=ApprovalStatus.APPROVED)
    r = client.post("/auth/login", data={"email": "n@example.com", "password": "Pass12345"})
    assert r.status_code == 302


def test_logout(app, client):
    make_user(app, "d@example.com", Role.DONOR)
    client.post("/auth/login", data={"email": "d@example.com", "password": "Pass12345"})
    r = client.post("/auth/logout")
    assert r.status_code == 302
    assert client.get("/dashboard").status_code == 302   # logged out again


def test_open_redirect_blocked(app, client):
    make_user(app, "d@example.com", Role.DONOR)
    r = client.post("/auth/login?next=https://evil.example.com",
                    data={"email": "d@example.com", "password": "Pass12345"})
    assert r.status_code == 302
    assert "evil.example.com" not in r.headers["Location"]
