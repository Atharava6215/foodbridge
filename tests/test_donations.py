import io
import os
from datetime import datetime, timedelta

from PIL import Image

from app.extensions import db
from app.models import Donation, DonationImage, DonorProfile, FoodCategory, Ngo, User
from manage import create_admin

FMT = "%Y-%m-%dT%H:%M"


def _user(email, role):
    u = User(email=email, full_name=role.title(), role=role)
    u.set_password("Pass12345")
    db.session.add(u)
    db.session.flush()
    return u


def setup(app):
    with app.app_context():
        cooked = FoodCategory(name="Cooked food", kind="both")
        grains = FoodCategory(name="Grains", kind="both")
        db.session.add_all([cooked, grains])
        donors = []
        for e in ("d1@x.com", "d2@x.com"):
            u = _user(e, "donor")
            dp = DonorProfile(user_id=u.id)
            db.session.add(dp)
            donors.append(dp)
        for i, e in enumerate(("n1@x.com", "n2@x.com"), 1):
            u = _user(e, "ngo")
            db.session.add(Ngo(user_id=u.id, org_name=f"NGO{i}", phone="1",
                               approval_status="approved"))
        db.session.commit()
        return {"cooked": cooked.id, "grains": grains.id, "d1": donors[0].id, "d2": donors[1].id}


def login(client, email):
    client.post("/auth/login", data={"email": email, "password": "Pass12345"})


def make_donation(app, ids, donor="d1", **over):
    now = datetime.now()
    values = dict(donor_id=ids[donor], category_id=ids["cooked"], food_name="Veg Pulao",
                  food_type="Veg", quantity=10, unit="plates",
                  prepared_at=now - timedelta(minutes=30), pickup_deadline=now + timedelta(hours=3),
                  storage_condition="Hot holding", pickup_address="12 Market Road",
                  pickup_from=now - timedelta(minutes=10), pickup_to=now + timedelta(hours=2),
                  status="Pending")
    values.update(over)
    with app.app_context():
        d = Donation(**values)
        db.session.add(d)
        db.session.commit()
        return d.id


def form_data(ids, **over):
    now = datetime.now()
    data = {"food_name": "Veg Pulao", "category_id": ids["cooked"], "food_type": "Veg",
            "quantity": "10", "unit": "plates",
            "prepared_at": (now - timedelta(minutes=30)).strftime(FMT),
            "pickup_deadline": (now + timedelta(hours=3)).strftime(FMT),
            "storage_condition": "Hot holding", "allergen_info": "Contains rice",
            "packaging_info": "Steel container", "pickup_address": "12 Market Road",
            "pickup_from": now.strftime(FMT),
            "pickup_to": (now + timedelta(hours=2)).strftime(FMT),
            "confirm_safety": "y"}
    data.update(over)
    return data


def status_of(app, did):
    with app.app_context():
        return db.session.get(Donation, did).status


def count(app):
    with app.app_context():
        return Donation.query.count()


def png_file():
    buf = io.BytesIO()
    Image.new("RGB", (30, 30), "green").save(buf, "PNG")
    buf.seek(0)
    return buf


def test_donor_creates_valid_donation(app, client):
    ids = setup(app)
    login(client, "d1@x.com")
    r = client.post("/donations/new", data=form_data(ids))
    assert r.status_code == 302
    with app.app_context():
        d = Donation.query.one()
        assert d.status == "Pending" and d.ngo_id is None and d.donor_id == ids["d1"]


def test_deadline_in_past_rejected(app, client):
    ids = setup(app)
    login(client, "d1@x.com")
    past = (datetime.now() - timedelta(hours=1)).strftime(FMT)
    r = client.post("/donations/new", data=form_data(ids, pickup_deadline=past))
    assert r.status_code == 200 and count(app) == 0


def test_cooked_food_time_limit(app, client):
    ids = setup(app)
    login(client, "d1@x.com")
    data = form_data(ids,
                     prepared_at=(datetime.now() - timedelta(hours=2)).strftime(FMT),
                     pickup_deadline=(datetime.now() + timedelta(hours=3)).strftime(FMT))
    r = client.post("/donations/new", data=data)
    assert r.status_code == 200 and b"within 4 hours" in r.data and count(app) == 0
    # the same times are fine for grains
    data["category_id"] = ids["grains"]
    assert client.post("/donations/new", data=data).status_code == 302


def test_must_confirm_safety(app, client):
    ids = setup(app)
    login(client, "d1@x.com")
    data = form_data(ids)
    del data["confirm_safety"]
    assert client.post("/donations/new", data=data).status_code == 200
    assert count(app) == 0


def test_available_hides_pickup_until_accepted(app, client):
    ids = setup(app)
    did = make_donation(app, ids)
    login(client, "n1@x.com")
    r = client.get(f"/donations/{did}")
    assert r.status_code == 200 and b"12 Market Road" not in r.data
    client.post(f"/donations/{did}/accept")
    r = client.get(f"/donations/{did}")
    assert b"12 Market Road" in r.data


def test_first_ngo_wins_second_cannot_accept(app, client):
    ids = setup(app)
    did = make_donation(app, ids)
    n2 = app.test_client()
    login(client, "n1@x.com")
    login(n2, "n2@x.com")
    client.post(f"/donations/{did}/accept")
    n2.post(f"/donations/{did}/accept")
    with app.app_context():
        d = db.session.get(Donation, did)
        assert d.status == "Accepted" and d.ngo.org_name == "NGO1"
    assert n2.get(f"/donations/{did}").status_code == 404


def test_reject_needs_reason_then_rejects(app, client):
    ids = setup(app)
    did = make_donation(app, ids)
    login(client, "n1@x.com")
    client.post(f"/donations/{did}/reject", data={"reason": ""})
    assert status_of(app, did) == "Pending"
    client.post(f"/donations/{did}/reject", data={"reason": "No storage space"})
    with app.app_context():
        d = db.session.get(Donation, did)
        assert d.status == "Rejected" and d.rejection_reason == "No storage space"


def test_donor_cancel_and_cancelled_cannot_be_accepted(app, client):
    ids = setup(app)
    did = make_donation(app, ids)
    ngo = app.test_client()
    login(client, "d1@x.com")
    login(ngo, "n1@x.com")
    client.post(f"/donations/{did}/cancel")
    assert status_of(app, did) == "Cancelled"
    ngo.post(f"/donations/{did}/accept")
    with app.app_context():
        d = db.session.get(Donation, did)
        assert d.status == "Cancelled" and d.ngo_id is None


def test_full_lifecycle(app, client):
    ids = setup(app)
    did = make_donation(app, ids)
    ngo = app.test_client()
    login(client, "d1@x.com")
    login(ngo, "n1@x.com")
    ngo.post(f"/donations/{did}/accept")
    assert status_of(app, did) == "Accepted"
    client.post(f"/donations/{did}/ready")
    assert status_of(app, did) == "Ready for Pickup"
    client.post(f"/donations/{did}/cancel")            # too late to cancel
    assert status_of(app, did) == "Ready for Pickup"
    ngo.post(f"/donations/{did}/completed")            # cannot skip Collected
    assert status_of(app, did) == "Ready for Pickup"
    ngo.post(f"/donations/{did}/collected")
    assert status_of(app, did) == "Collected"
    ngo.post(f"/donations/{did}/completed")
    assert status_of(app, did) == "Completed"


def test_expired_donation_not_acceptable(app, client):
    ids = setup(app)
    now = datetime.now()
    did = make_donation(app, ids, prepared_at=now - timedelta(hours=5),
                        pickup_deadline=now - timedelta(hours=1),
                        pickup_from=now - timedelta(hours=4), pickup_to=now - timedelta(hours=2))
    login(client, "n1@x.com")
    r = client.get("/donations/available")
    assert r.status_code == 200 and b"Veg Pulao" not in r.data
    client.post(f"/donations/{did}/accept")
    assert status_of(app, did) == "Expired"


def test_other_donor_cannot_view_or_cancel(app, client):
    ids = setup(app)
    did = make_donation(app, ids)
    login(client, "d2@x.com")
    assert client.get(f"/donations/{did}").status_code == 404
    client.post(f"/donations/{did}/cancel")
    assert status_of(app, did) == "Pending"


def test_role_protection(app, client):
    ids = setup(app)
    did = make_donation(app, ids)
    assert client.get("/donations/available").status_code == 302   # anonymous
    login(client, "d1@x.com")
    assert client.post(f"/donations/{did}/accept").status_code == 403
    assert client.get("/donations/available").status_code == 403
    assert client.get("/donations/all").status_code == 403
    ngo = app.test_client()
    login(ngo, "n1@x.com")
    assert ngo.get("/donations/new").status_code == 403
    assert ngo.get("/donations/mine").status_code == 403


def test_invalid_uploads_rejected(app, client, tmp_path):
    app.config["UPLOAD_FOLDER"] = str(tmp_path)
    ids = setup(app)
    login(client, "d1@x.com")
    fake = dict(form_data(ids), image=(io.BytesIO(b"this is not an image"), "evil.jpg"))
    r = client.post("/donations/new", data=fake, content_type="multipart/form-data")
    assert r.status_code == 200 and count(app) == 0
    exe = dict(form_data(ids), image=(io.BytesIO(b"MZ..."), "virus.exe"))
    r = client.post("/donations/new", data=exe, content_type="multipart/form-data")
    assert r.status_code == 200 and count(app) == 0


def test_valid_image_stored_safely_and_access_controlled(app, client, tmp_path):
    app.config["UPLOAD_FOLDER"] = str(tmp_path)
    ids = setup(app)
    login(client, "d1@x.com")
    data = dict(form_data(ids), image=(png_file(), "my food.png"))
    r = client.post("/donations/new", data=data, content_type="multipart/form-data")
    assert r.status_code == 302
    with app.app_context():
        img = DonationImage.query.one()
        image_id, stored = img.id, img.stored_filename
        assert stored != "my food.png" and stored.endswith(".png")
    assert os.path.exists(os.path.join(str(tmp_path), "donations", stored))
    assert client.get(f"/donations/image/{image_id}").status_code == 200
    other = app.test_client()
    login(other, "d2@x.com")
    assert other.get(f"/donations/image/{image_id}").status_code == 404
    ngo = app.test_client()
    login(ngo, "n1@x.com")
    assert ngo.get(f"/donations/image/{image_id}").status_code == 200


def test_admin_can_list_and_view(app, client):
    ids = setup(app)
    did = make_donation(app, ids)
    with app.app_context():
        create_admin("boss@example.com", "Boss", "StrongPass123")
    client.post("/auth/login", data={"email": "boss@example.com", "password": "StrongPass123"})
    r = client.get("/donations/all")
    assert r.status_code == 200 and b"Veg Pulao" in r.data
    r = client.get(f"/donations/{did}")
    assert r.status_code == 200 and b"12 Market Road" in r.data