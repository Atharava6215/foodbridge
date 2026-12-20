from datetime import date, datetime, timedelta

from app.extensions import db
from app.models import (BeneficiaryProfile, DonorProfile, FoodCategory, FoodRequest,
                        MealFeedback, Menu, MenuOption, Ngo, User)
from app.services.feedback_service import feedback_summary


def _user(email, role):
    u = User(email=email, full_name=role, role=role)
    u.set_password("Pass12345")
    db.session.add(u)
    db.session.flush()
    return u


def setup(app, menu_status="finalized"):
    with app.app_context():
        cat = FoodCategory(name="Grains", kind="both")
        db.session.add(cat)
        nu = _user("n@x.com", "ngo")
        ngo = Ngo(user_id=nu.id, org_name="Org", phone="1", approval_status="approved")
        db.session.add(ngo)
        du = _user("d@x.com", "donor")
        db.session.add(DonorProfile(user_id=du.id))
        bu = _user("b@x.com", "beneficiary")
        db.session.flush()
        bp = BeneficiaryProfile(user_id=bu.id, ngo_id=ngo.id, display_name="B", code="U1")
        menu = Menu(ngo_id=ngo.id, title="Lunch", menu_date=date(2030, 1, 2),
                    voting_start=datetime(2000, 1, 1), voting_end=datetime(2001, 1, 1),
                    status=menu_status)
        menu.options.append(MenuOption(name="Khichdi"))
        db.session.add_all([bp, menu])
        db.session.commit()
        return {"cat": cat.id, "menu": menu.id, "ngo": ngo.id}


def login(client, email):
    client.post("/auth/login", data={"email": email, "password": "Pass12345"})


def req_data(ids, **over):
    d = {"category_id": ids["cat"], "item_name": "Rice", "quantity": "50", "unit": "kg",
         "priority": "high", "required_by": (date.today() + timedelta(days=3)).isoformat(),
         "notes": ""}
    d.update(over)
    return d


def test_ngo_posts_request_and_donor_sees_it(app, client):
    ids = setup(app)
    login(client, "n@x.com")
    assert client.post("/requests/new", data=req_data(ids)).status_code == 302
    donor = app.test_client()
    login(donor, "d@x.com")
    r = donor.get("/requests/open")
    assert r.status_code == 200 and b"Rice" in r.data


def test_past_required_date_rejected(app, client):
    ids = setup(app)
    login(client, "n@x.com")
    past = (date.today() - timedelta(days=1)).isoformat()
    r = client.post("/requests/new", data=req_data(ids, required_by=past))
    assert r.status_code == 200
    with app.app_context():
        assert FoodRequest.query.count() == 0


def test_cancelled_request_hidden_from_donors(app, client):
    ids = setup(app)
    login(client, "n@x.com")
    client.post("/requests/new", data=req_data(ids))
    with app.app_context():
        rid = FoodRequest.query.one().id
    client.post(f"/requests/{rid}/cancel")
    donor = app.test_client()
    login(donor, "d@x.com")
    assert b"Rice" not in donor.get("/requests/open").data


def test_request_role_protection(app, client):
    ids = setup(app)
    login(client, "d@x.com")
    assert client.get("/requests/new").status_code == 403
    assert client.get("/requests/mine").status_code == 403
    ngo = app.test_client()
    login(ngo, "n@x.com")
    assert ngo.get("/requests/open").status_code == 403


def fb(client, ids, **over):
    d = {"rating": "4", "taste": "good", "spice": "just_right", "quantity": "enough",
         "comment": "Nice"}
    d.update(over)
    return client.post(f"/user/beneficiary/menus/{ids['menu']}/feedback", data=d)


def test_feedback_saved_once_only(app, client):
    ids = setup(app)
    login(client, "b@x.com")
    fb(client, ids)
    fb(client, ids, rating="1")
    with app.app_context():
        assert MealFeedback.query.count() == 1
        assert MealFeedback.query.one().rating == 4


def test_invalid_rating_rejected(app, client):
    ids = setup(app)
    login(client, "b@x.com")
    fb(client, ids, rating="9")
    fb(client, ids, rating="0")
    with app.app_context():
        assert MealFeedback.query.count() == 0


def test_feedback_needs_finalized_menu(app, client):
    ids = setup(app, menu_status="closed")
    login(client, "b@x.com")
    fb(client, ids)
    with app.app_context():
        assert MealFeedback.query.count() == 0


def test_feedback_summary_average(app, client):
    ids = setup(app)
    with app.app_context():
        bp = BeneficiaryProfile.query.one()
        extra = BeneficiaryProfile(ngo_id=ids["ngo"], display_name="C", code="B2")
        db.session.add(extra)
        db.session.flush()
        for p, rating in ((bp, 5), (extra, 3)):
            db.session.add(MealFeedback(menu_id=ids["menu"], beneficiary_id=p.id, rating=rating,
                                        taste="good", spice="just_right", quantity="enough"))
        db.session.commit()
        s = feedback_summary(db.session.get(Menu, ids["menu"]))
        assert s["count"] == 2 and s["average"] == 4.0
        assert s["ratings"] == [0, 0, 1, 0, 1]


def test_ngo_sees_feedback_page(app, client):
    ids = setup(app)
    login(client, "b@x.com")
    fb(client, ids)
    ngo = app.test_client()
    login(ngo, "n@x.com")
    r = ngo.get("/ngo/feedback")
    assert r.status_code == 200 and b"Nice" in r.data