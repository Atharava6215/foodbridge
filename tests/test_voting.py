from datetime import date, datetime

import pytest
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import (AuditLog, BeneficiaryProfile, MealPreference, Menu, MenuOption,
                        Ngo, User, Vote)
from app.services.vote_service import spice_results


def _user(email, role):
    u = User(email=email, full_name=role, role=role)
    u.set_password("Pass12345")
    db.session.add(u)
    db.session.flush()
    return u


def setup(app, status="voting_open"):
    with app.app_context():
        nu = _user("n@x.com", "ngo")
        ngo = Ngo(user_id=nu.id, org_name="Org", phone="1", approval_status="approved")
        db.session.add(ngo)
        db.session.flush()
        bu = _user("b@x.com", "beneficiary")
        bp = BeneficiaryProfile(user_id=bu.id, ngo_id=ngo.id, display_name="B",
                                code="U1", has_device=True)
        menu = Menu(ngo_id=ngo.id, title="Lunch", menu_date=date(2030, 1, 2),
                    voting_start=datetime(2000, 1, 1), voting_end=datetime(2099, 1, 1),
                    status=status)
        menu.options.append(MenuOption(name="Khichdi"))
        menu.options.append(MenuOption(name="Pulao"))
        db.session.add_all([bp, menu])
        db.session.commit()
        return {"ngo": ngo.id, "menu": menu.id, "bp": bp.id,
                "opt": [o.id for o in menu.options]}


def login(client, email):
    client.post("/auth/login", data={"email": email, "password": "Pass12345"})


def vote_url(ids):
    return f"/user/beneficiary/menus/{ids['menu']}/vote"


def test_self_vote_saved_with_spice(app, client):
    ids = setup(app)
    login(client, "b@x.com")
    r = client.post(vote_url(ids), data={"option_id": ids["opt"][0], "spice_level": "Mild"})
    assert r.status_code == 302
    with app.app_context():
        v = Vote.query.one()
        assert v.entry_mode == "SELF" and v.entered_by is None
        assert MealPreference.query.one().spice_level == "Mild"


def test_duplicate_vote_prevented(app, client):
    ids = setup(app)
    login(client, "b@x.com")
    data = {"option_id": ids["opt"][0], "spice_level": "Mild"}
    client.post(vote_url(ids), data=data)
    client.post(vote_url(ids), data={"option_id": ids["opt"][1], "spice_level": "Medium"})
    with app.app_context():
        assert Vote.query.count() == 1
        assert Vote.query.one().option_id == ids["opt"][0]


def test_database_blocks_duplicate_even_if_code_is_bypassed(app):
    ids = setup(app)
    with app.app_context():
        db.session.add(Vote(menu_id=ids["menu"], option_id=ids["opt"][0], beneficiary_id=ids["bp"]))
        db.session.commit()
        db.session.add(Vote(menu_id=ids["menu"], option_id=ids["opt"][1], beneficiary_id=ids["bp"]))
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()


def test_cannot_vote_when_poll_not_open(app, client):
    ids = setup(app, status="closed")
    login(client, "b@x.com")
    client.post(vote_url(ids), data={"option_id": ids["opt"][0], "spice_level": "Mild"})
    with app.app_context():
        assert Vote.query.count() == 0


def test_invalid_spice_rejected(app, client):
    ids = setup(app)
    login(client, "b@x.com")
    client.post(vote_url(ids), data={"option_id": ids["opt"][0], "spice_level": "Nuclear"})
    with app.app_context():
        assert Vote.query.count() == 0


def test_staff_assisted_vote_is_marked_and_audited(app, client):
    ids = setup(app)
    with app.app_context():
        p = BeneficiaryProfile(ngo_id=ids["ngo"], display_name="No Phone", code="B9")
        db.session.add(p)
        db.session.commit()
        pid = p.id
    login(client, "n@x.com")
    r = client.post(f"/ngo/menus/{ids['menu']}/assist",
                    data={"beneficiary_id": pid, "option_id": ids["opt"][1], "spice_level": "Extra Spicy"})
    assert r.status_code == 302
    with app.app_context():
        v = Vote.query.filter_by(beneficiary_id=pid).one()
        assert v.entry_mode == "STAFF_ASSISTED" and v.entered_by is not None
        assert AuditLog.query.filter_by(action="vote_staff_assisted").count() == 1
    client.post(f"/ngo/menus/{ids['menu']}/assist",
                data={"beneficiary_id": pid, "option_id": ids["opt"][0], "spice_level": "Mild"})
    with app.app_context():
        assert Vote.query.filter_by(beneficiary_id=pid).count() == 1


def test_staff_cannot_enter_vote_for_other_ngos_person(app, client):
    ids = setup(app)
    with app.app_context():
        u2 = _user("n2@x.com", "ngo")
        other = Ngo(user_id=u2.id, org_name="Other", phone="1", approval_status="approved")
        db.session.add(other)
        db.session.flush()
        p = BeneficiaryProfile(ngo_id=other.id, display_name="X", code="B1")
        db.session.add(p)
        db.session.commit()
        pid = p.id
    login(client, "n@x.com")
    r = client.post(f"/ngo/menus/{ids['menu']}/assist",
                    data={"beneficiary_id": pid, "option_id": ids["opt"][0], "spice_level": "Mild"})
    assert r.status_code == 404
    with app.app_context():
        assert Vote.query.count() == 0


def test_spice_results_percent(app, client):
    ids = setup(app)
    login(client, "b@x.com")
    client.post(vote_url(ids), data={"option_id": ids["opt"][0], "spice_level": "Mild"})
    with app.app_context():
        rows, total = spice_results(db.session.get(Menu, ids["menu"]))
        assert total == 1
        mild = next(r for r in rows if r["level"] == "Mild")
        assert mild["votes"] == 1 and mild["percent"] == 100.0