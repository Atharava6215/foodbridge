from app.models import Donation, Ngo, User, Vote
from manage import clear_demo, seed_demo


def test_seed_creates_labelled_demo_and_refuses_twice(app):
    with app.app_context():
        assert seed_demo()[0]
        assert not seed_demo()[0]
        assert Ngo.query.one().org_name.startswith("DEMO")
        assert Donation.query.one().food_name.startswith("DEMO")
        assert Vote.query.count() == 3
        assert all(u.email.endswith("@demo.foodbridge.local") for u in User.query.all())


def test_clear_removes_only_demo(app):
    with app.app_context():
        real = User(email="real@x.com", full_name="Real", role="donor")
        real.set_password("Pass12345")
        from app.extensions import db
        db.session.add(real)
        db.session.commit()
        seed_demo()
        assert clear_demo()[0]
        assert [u.email for u in User.query.all()] == ["real@x.com"]
        assert Vote.query.count() == 0