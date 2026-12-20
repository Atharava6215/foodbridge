from app.extensions import db
from app.models import ApprovalStatus, DonorProfile, Ngo, Role, User


def create(app, email, role):
    with app.app_context():
        u = User(email=email, full_name="T " + role, role=role)
        u.set_password("Pass12345")
        db.session.add(u)
        db.session.flush()
        if role == Role.DONOR:
            db.session.add(DonorProfile(user_id=u.id))
        if role == Role.NGO:
            db.session.add(Ngo(user_id=u.id, org_name="Org", phone="9876543210",
                               approval_status=ApprovalStatus.APPROVED))
        db.session.commit()


def login(client, email):
    return client.post("/auth/login", data={"email": email, "password": "Pass12345"})


def test_anonymous_redirected_from_all_panels(client):
    for url in ("/admin/", "/ngo/", "/user/donor", "/user/beneficiary"):
        r = client.get(url)
        assert r.status_code == 302 and "/auth/login" in r.headers["Location"]


def test_donor_goes_to_donor_dashboard(app, client):
    create(app, "d@x.com", Role.DONOR)
    r = login(client, "d@x.com")
    assert r.headers["Location"].endswith("/dashboard")
    r = client.get("/dashboard")
    assert r.headers["Location"].endswith("/user/donor")
    assert client.get("/user/donor").status_code == 200


def test_ngo_goes_to_ngo_dashboard(app, client):
    create(app, "n@x.com", Role.NGO)
    login(client, "n@x.com")
    assert client.get("/dashboard").headers["Location"].endswith("/ngo/")
    assert client.get("/ngo/").status_code == 200


def test_donor_blocked_from_other_panels(app, client):
    create(app, "d@x.com", Role.DONOR)
    login(client, "d@x.com")
    assert client.get("/admin/").status_code == 403
    assert client.get("/ngo/").status_code == 403
    assert client.get("/user/beneficiary").status_code == 403


def test_ngo_blocked_from_admin_and_user_panels(app, client):
    create(app, "n@x.com", Role.NGO)
    login(client, "n@x.com")
    assert client.get("/admin/").status_code == 403
    assert client.get("/user/donor").status_code == 403


def test_admin_can_open_admin_only(app, client):
    create(app, "a@x.com", Role.ADMIN)
    login(client, "a@x.com")
    assert client.get("/admin/").status_code == 200
    assert client.get("/ngo/").status_code == 403