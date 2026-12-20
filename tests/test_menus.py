from app.extensions import db
from app.models import (BeneficiaryProfile, Menu, MenuOption, Ngo, User, Vote)
from app.services.menu_service import poll_results


def make_ngo(app, email, org="Org"):
    with app.app_context():
        u = User(email=email, full_name="N", role="ngo")
        u.set_password("Pass12345")
        db.session.add(u)
        db.session.flush()
        db.session.add(Ngo(user_id=u.id, org_name=org, phone="9876543210",
                           approval_status="approved"))
        db.session.commit()


def login(client, email):
    client.post("/auth/login", data={"email": email, "password": "Pass12345"})


def menu_data(**over):
    data = {"title": "Tomorrow lunch", "menu_date": "2030-01-02", "meal_type": "lunch",
            "poll_question": "What should tomorrow's menu be?",
            "voting_start": "2030-01-01T08:00", "voting_end": "2099-01-01T20:00",
            "options_text": "Roti and Bhaji\nKhichdi\nPulao\nDal Rice"}
    data.update(over)
    return data


def create_menu(client):
    return client.post("/ngo/menus/new", data=menu_data())


def test_create_menu_with_options(app, client):
    make_ngo(app, "n@x.com")
    login(client, "n@x.com")
    assert create_menu(client).status_code == 302
    with app.app_context():
        menu = Menu.query.first()
        assert menu.status == "draft" and len(menu.options) == 4


def test_menu_needs_two_options(app, client):
    make_ngo(app, "n@x.com")
    login(client, "n@x.com")
    r = client.post("/ngo/menus/new", data=menu_data(options_text="Only one"))
    assert r.status_code == 200
    with app.app_context():
        assert Menu.query.count() == 0


def test_poll_lifecycle(app, client):
    make_ngo(app, "n@x.com")
    login(client, "n@x.com")
    create_menu(client)
    with app.app_context():
        menu = Menu.query.first()
        menu_id, option_id = menu.id, menu.options[0].id
    client.post(f"/ngo/menus/{menu_id}/finalize", data={"option_id": option_id})
    with app.app_context():
        assert db.session.get(Menu, menu_id).status == "draft"       # cannot finalize yet
    client.post(f"/ngo/menus/{menu_id}/open")
    with app.app_context():
        assert db.session.get(Menu, menu_id).status == "voting_open"
    client.post(f"/ngo/menus/{menu_id}/close")
    client.post(f"/ngo/menus/{menu_id}/finalize", data={"option_id": option_id, "note": "Budget ok"})
    with app.app_context():
        menu = db.session.get(Menu, menu_id)
        assert menu.status == "finalized" and menu.final_option_id == option_id


def test_other_ngo_cannot_access_menu(app, client):
    make_ngo(app, "a@x.com", "A")
    make_ngo(app, "b@x.com", "B")
    login(client, "a@x.com")
    create_menu(client)
    with app.app_context():
        menu_id = Menu.query.first().id
    other = app.test_client()
    login(other, "b@x.com")
    assert other.get(f"/ngo/menus/{menu_id}").status_code == 404
    assert other.post(f"/ngo/menus/{menu_id}/open").status_code == 404


def test_poll_results_percentages(app, client):
    make_ngo(app, "n@x.com")
    login(client, "n@x.com")
    create_menu(client)
    with app.app_context():
        menu = Menu.query.first()
        ngo = Ngo.query.first()
        a, b = menu.options[0], menu.options[1]
        people = []
        for i in range(3):
            p = BeneficiaryProfile(ngo_id=ngo.id, display_name=f"P{i}", code=f"C{i}")
            db.session.add(p)
            people.append(p)
        db.session.flush()
        for p, opt in zip(people, (a, a, b)):
            db.session.add(Vote(menu_id=menu.id, option_id=opt.id, beneficiary_id=p.id))
        db.session.commit()
        rows, total = poll_results(menu)
        assert total == 3
        assert rows[0]["votes"] == 2 and rows[0]["percent"] == 66.7
        assert rows[1]["votes"] == 1 and rows[1]["percent"] == 33.3
        assert rows[2]["votes"] == 0 and rows[2]["percent"] == 0.0