from datetime import date, timedelta

from app.extensions import db
from app.models import DonorProfile, FoodWastage, Ngo, User
from app.services.wastage_service import summary, wastage_percent


def _user(email, role):
    u = User(email=email, full_name=role, role=role)
    u.set_password("Pass12345")
    db.session.add(u)
    db.session.flush()
    return u


def setup(app):
    with app.app_context():
        for i, e in enumerate(("n1@x.com", "n2@x.com"), 1):
            u = _user(e, "ngo")
            db.session.add(Ngo(user_id=u.id, org_name=f"NGO{i}", phone="1", approval_status="approved"))
        du = _user("d@x.com", "donor")
        db.session.add(DonorProfile(user_id=du.id))
        db.session.commit()


def login(client, email):
    client.post("/auth/login", data={"email": email, "password": "Pass12345"})


def data(**over):
    d = {"record_date": date.today().isoformat(), "meal_name": "Dal Rice",
         "meals_prepared": "100", "meals_served": "90", "leftover_qty": "4",
         "discarded_qty": "1", "unit": "kg", "reason": "Fewer people came"}
    d.update(over)
    return d


def test_percent_calculation():
    assert wastage_percent(100, 90) == 10.0
    assert wastage_percent(0, 0) == 0.0
    assert wastage_percent(3, 2) == 33.3


def test_record_saved(app, client):
    setup(app)
    login(client, "n1@x.com")
    assert client.post("/wastage/", data=data()).status_code == 302
    with app.app_context():
        r = FoodWastage.query.one()
        assert r.meals_prepared == 100 and r.meals_served == 90


def test_served_more_than_prepared_rejected(app, client):
    setup(app)
    login(client, "n1@x.com")
    r = client.post("/wastage/", data=data(meals_served="150"))
    assert r.status_code == 200
    with app.app_context():
        assert FoodWastage.query.count() == 0


def test_negative_and_future_rejected(app, client):
    setup(app)
    login(client, "n1@x.com")
    client.post("/wastage/", data=data(leftover_qty="-2"))
    future = (date.today() + timedelta(days=2)).isoformat()
    client.post("/wastage/", data=data(record_date=future))
    with app.app_context():
        assert FoodWastage.query.count() == 0


def test_summary_totals_and_isolation(app, client):
    setup(app)
    login(client, "n1@x.com")
    client.post("/wastage/", data=data())
    client.post("/wastage/", data=data(meals_prepared="50", meals_served="50"))
    with app.app_context():
        n1, n2 = Ngo.query.order_by(Ngo.id).all()
        s1, s2 = summary(n1), summary(n2)
        assert s1["total_prepared"] == 150 and s1["total_served"] == 140
        assert s1["unserved"] == 10 and s1["percent"] == 6.7
        assert s2["total_prepared"] == 0


def test_wastage_role_protection(app, client):
    setup(app)
    assert client.get("/wastage/").status_code == 302
    login(client, "d@x.com")
    assert client.get("/wastage/").status_code == 403