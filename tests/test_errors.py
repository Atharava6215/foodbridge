def test_404_is_html_page(client):
    r = client.get("/does-not-exist")
    assert r.status_code == 404
    assert b"Page not found" in r.data


def test_404_json_when_requested(client):
    r = client.get("/does-not-exist", headers={"Accept": "application/json"})
    assert r.status_code == 404
    assert r.get_json()["error"]


def test_403_page_for_wrong_role(app, client):
    from app.extensions import db
    from app.models import DonorProfile, User
    with app.app_context():
        u = User(email="d@x.com", full_name="D", role="donor")
        u.set_password("Pass12345")
        db.session.add(u)
        db.session.flush()
        db.session.add(DonorProfile(user_id=u.id))
        db.session.commit()
    client.post("/auth/login", data={"email": "d@x.com", "password": "Pass12345"})
    r = client.get("/ngo/")
    assert r.status_code == 403
    assert b"Access denied" in r.data