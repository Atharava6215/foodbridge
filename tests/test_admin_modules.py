from datetime import date, datetime

from app.extensions import db
from app.models import (AuditLog, BeneficiaryProfile, Complaint, DonorProfile, MealFeedback,
                        Menu, MenuOption, Ngo, Notification, User, Vote)
from manage import create_admin


def make_user(app, email, role, name=None):
    with app.app_context():
        u = User(email=email, full_name=name or role.title(), role=role)
        u.set_password("Pass12345")
        db.session.add(u)
        db.session.flush()
        if role == "donor":
            db.session.add(DonorProfile(user_id=u.id))
        if role == "ngo":
            db.session.add(Ngo(user_id=u.id, org_name="Org " + email, phone="1",
                               approval_status="approved"))
        db.session.commit()
        return u.id


def login(client, email, password="Pass12345"):
    return client.post("/auth/login", data={"email": email, "password": password})


def login_admin(app, client):
    with app.app_context():
        create_admin("boss@example.com", "Boss", "StrongPass123")
    login(client, "boss@example.com", "StrongPass123")


def seed_votes(app):
    make_user(app, "n@x.com", "ngo")
    with app.app_context():
        ngo = Ngo.query.one()
        menu = Menu(ngo_id=ngo.id, title="Festival Lunch", menu_date=date(2030, 1, 2),
                    voting_start=datetime(2000, 1, 1), voting_end=datetime(2099, 1, 1),
                    status="finalized")
        menu.options.append(MenuOption(name="Khichdi"))
        menu.options.append(MenuOption(name="Pulao"))
        people = [BeneficiaryProfile(ngo_id=ngo.id, display_name=f"P{i}", code=f"C{i}")
                  for i in range(2)]
        db.session.add(menu)
        db.session.add_all(people)
        db.session.flush()
        db.session.add(Vote(menu_id=menu.id, option_id=menu.options[0].id,
                            beneficiary_id=people[0].id))
        db.session.add(Vote(menu_id=menu.id, option_id=menu.options[1].id,
                            beneficiary_id=people[1].id, entry_mode="STAFF_ASSISTED"))
        for p, rating in zip(people, (5, 3)):
            db.session.add(MealFeedback(menu_id=menu.id, beneficiary_id=p.id, rating=rating,
                                        taste="good", spice="just_right", quantity="enough"))
        db.session.commit()


# ---------- users ----------
def test_admin_lists_users(app, client):
    make_user(app, "d@x.com", "donor", "Asha Donor")
    login_admin(app, client)
    r = client.get("/admin/users")
    assert r.status_code == 200 and b"Asha Donor" in r.data


def test_user_search_and_role_filter(app, client):
    make_user(app, "d@x.com", "donor")
    make_user(app, "n@x.com", "ngo")
    login_admin(app, client)
    r = client.get("/admin/users?role=donor")
    assert b"d@x.com" in r.data and b"n@x.com" not in r.data
    r = client.get("/admin/users?q=n@x")
    assert b"n@x.com" in r.data and b"d@x.com" not in r.data


def test_deactivate_user_ends_session_and_blocks_login(app, client):
    uid = make_user(app, "d@x.com", "donor")
    donor = app.test_client()
    login(donor, "d@x.com")
    assert donor.get("/user/donor").status_code == 200
    login_admin(app, client)
    assert client.post(f"/admin/users/{uid}/toggle").status_code == 302
    assert donor.get("/user/donor").status_code == 302       # session no longer valid
    assert login(app.test_client(), "d@x.com").status_code == 403
    with app.app_context():
        assert AuditLog.query.filter_by(action="user_deactivated").count() == 1
    client.post(f"/admin/users/{uid}/toggle")                  # activate again
    assert login(app.test_client(), "d@x.com").status_code == 302


def test_cannot_deactivate_admin(app, client):
    login_admin(app, client)
    with app.app_context():
        admin_id = User.query.filter_by(role="admin").one().id
    client.post(f"/admin/users/{admin_id}/toggle")
    with app.app_context():
        assert db.session.get(User, admin_id).is_active_account is True
        assert AuditLog.query.filter_by(action="user_deactivated").count() == 0


def test_non_admin_cannot_manage_users(app, client):
    other = make_user(app, "n@x.com", "ngo")
    make_user(app, "d@x.com", "donor")
    login(client, "d@x.com")
    assert client.get("/admin/users").status_code == 403
    assert client.post(f"/admin/users/{other}/toggle").status_code == 403
    with app.app_context():
        assert db.session.get(User, other).is_active_account is True


# ---------- complaints ----------
def test_complaint_flow(app, client):
    uid = make_user(app, "d@x.com", "donor")
    login(client, "d@x.com")
    r = client.post("/complaints/new", data={"subject": "Pickup was late",
                                             "body": "The NGO team came two hours late."})
    assert r.status_code == 302
    admin = app.test_client()
    login_admin(app, admin)
    assert b"Pickup was late" in admin.get("/admin/complaints").data
    with app.app_context():
        cid = Complaint.query.one().id
    admin.post(f"/admin/complaints/{cid}/status", data={"status": "resolved"})
    with app.app_context():
        assert db.session.get(Complaint, cid).status == "resolved"
        assert Notification.query.filter_by(user_id=uid).count() == 1
        assert AuditLog.query.filter_by(action="complaint_resolved").count() == 1


def test_invalid_complaint_status_ignored(app, client):
    make_user(app, "d@x.com", "donor")
    login(client, "d@x.com")
    client.post("/complaints/new", data={"subject": "Problem", "body": "Something went wrong here."})
    admin = app.test_client()
    login_admin(app, admin)
    with app.app_context():
        cid = Complaint.query.one().id
    admin.post(f"/admin/complaints/{cid}/status", data={"status": "hacked"})
    with app.app_context():
        assert db.session.get(Complaint, cid).status == "open"


def test_short_complaint_rejected(app, client):
    make_user(app, "d@x.com", "donor")
    login(client, "d@x.com")
    r = client.post("/complaints/new", data={"subject": "Hi", "body": "short"})
    assert r.status_code == 200
    with app.app_context():
        assert Complaint.query.count() == 0


def test_admin_cannot_file_complaint(app, client):
    login_admin(app, client)
    assert client.get("/complaints/new").status_code == 403


def test_my_complaints_only_shows_own(app, client):
    make_user(app, "d1@x.com", "donor")
    make_user(app, "d2@x.com", "donor")
    login(client, "d1@x.com")
    client.post("/complaints/new", data={"subject": "Secret subject one",
                                         "body": "This belongs to donor one only."})
    other = app.test_client()
    login(other, "d2@x.com")
    assert b"Secret subject one" not in other.get("/complaints/mine").data
    assert b"Secret subject one" in client.get("/complaints/mine").data


# ---------- overviews and reports ----------
def test_feedback_overview(app, client):
    seed_votes(app)
    login_admin(app, client)
    r = client.get("/admin/feedback")
    assert r.status_code == 200
    assert b"Org n@x.com" in r.data and b"4.0" in r.data


def test_voting_activity(app, client):
    seed_votes(app)
    login_admin(app, client)
    r = client.get("/admin/voting")
    assert r.status_code == 200 and b"Festival Lunch" in r.data


def test_reports_and_dashboard_extras(app, client):
    seed_votes(app)
    login_admin(app, client)
    r = client.get("/admin/reports")
    assert r.status_code == 200 and b"Donations by status" in r.data
    r = client.get("/admin/")
    assert b"Votes cast" in r.data and b'data-stat="votes">2<' in r.data