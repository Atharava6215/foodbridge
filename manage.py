"""Command line tools. Run from the project root:
    python manage.py create-admin
    python manage.py seed-demo
    python manage.py clear-demo
"""
import getpass
import sys
from datetime import date, datetime, timedelta

from app import create_app
from app.extensions import db
from app.models import (AuditLog, BeneficiaryProfile, Donation, DonorProfile, FoodCategory,
                        FoodRequest, FoodWastage, MealFeedback, MealPreference, Menu,
                        MenuOption, Ngo, Role, User, Vote)

MIN_PASSWORD_LENGTH = 10
DEMO_DOMAIN = "@demo.foodbridge.local"
DEMO_PASSWORD = "DemoPass12345"


def create_admin(email, full_name, password):
    """Create an admin user. Returns (ok, message)."""
    email = (email or "").strip().lower()
    full_name = (full_name or "").strip()

    if "@" not in email or len(email) > 120:
        return False, "Invalid email."
    if len(full_name) < 2:
        return False, "Name is too short."
    if len(password or "") < MIN_PASSWORD_LENGTH:
        return False, f"Password must be at least {MIN_PASSWORD_LENGTH} characters."
    if not (any(c.isalpha() for c in password) and any(c.isdigit() for c in password)):
        return False, "Password must contain at least one letter and one digit."
    if User.query.filter_by(email=email).first():
        return False, "A user with this email already exists."

    user = User(email=email, full_name=full_name, role=Role.ADMIN)
    user.set_password(password)
    db.session.add(user)
    db.session.flush()
    db.session.add(AuditLog(user_id=user.id, action="admin_created_via_cli",
                            entity_type="user", entity_id=user.id,
                            details="Created with manage.py"))
    db.session.commit()
    return True, f"Admin created: {email}"


def _demo_users():
    return User.query.filter(User.email.like(f"%{DEMO_DOMAIN}")).all()


def seed_demo():
    """Create clearly labelled DEMO records. Safe to run once; refuses to run twice."""
    if _demo_users():
        return False, "Demo data already exists. Run clear-demo first."

    def user(email_name, name, role):
        u = User(email=email_name + DEMO_DOMAIN, full_name=name, role=role)
        u.set_password(DEMO_PASSWORD)
        db.session.add(u)
        db.session.flush()
        return u

    ngo_user = user("ngo", "DEMO NGO Contact", "ngo")
    ngo = Ngo(user_id=ngo_user.id, org_name="DEMO NGO (sample data)", phone="0000000000",
              city="Demo City", approval_status="approved")
    db.session.add(ngo)
    donor_user = user("donor", "DEMO Donor", "donor")
    donor = DonorProfile(user_id=donor_user.id)
    db.session.add(donor)
    ben_user = user("beneficiary", "DEMO Beneficiary", "beneficiary")
    db.session.flush()
    people = [BeneficiaryProfile(user_id=ben_user.id, ngo_id=ngo.id,
                                 display_name="DEMO Beneficiary", code="DEMO1", has_device=True)]
    for i in range(2, 5):
        people.append(BeneficiaryProfile(ngo_id=ngo.id, display_name=f"DEMO Person {i}",
                                         code=f"DEMO{i}"))
    db.session.add_all(people)

    cat = FoodCategory.query.filter_by(name="Cooked food").first()
    if cat is None:
        cat = FoodCategory(name="Cooked food", kind="both")
        db.session.add(cat)
        db.session.flush()

    now = datetime.now()
    db.session.add(Donation(
        donor_id=donor.id, category_id=cat.id, food_name="DEMO Veg Pulao (sample listing)",
        food_type="Veg", quantity=10, unit="plates", prepared_at=now - timedelta(minutes=30),
        pickup_deadline=now + timedelta(hours=3), storage_condition="Hot holding",
        pickup_address="DEMO address, not real", pickup_from=now,
        pickup_to=now + timedelta(hours=2), status="Pending"))
    db.session.add(FoodRequest(
        ngo_id=ngo.id, category_id=cat.id, item_name="DEMO Rice (sample request)",
        quantity=50, unit="kg", priority="medium",
        required_by=date.today() + timedelta(days=5), notes="DEMO data", status="open"))

    menu = Menu(ngo_id=ngo.id, title="DEMO Lunch Poll", menu_date=date.today() + timedelta(days=1),
                meal_type="lunch", voting_start=now - timedelta(hours=1),
                voting_end=now + timedelta(days=1), status="voting_open")
    for name in ("Roti and Bhaji", "Khichdi", "Pulao", "Dal Rice"):
        menu.options.append(MenuOption(name=name))
    db.session.add(menu)
    db.session.flush()
    for p, opt, spice in zip(people[1:], menu.options, ("Mild", "Medium", "No Spicy")):
        db.session.add(Vote(menu_id=menu.id, option_id=opt.id, beneficiary_id=p.id,
                            entry_mode="STAFF_ASSISTED", entered_by=ngo_user.id))
        db.session.add(MealPreference(menu_id=menu.id, beneficiary_id=p.id, spice_level=spice,
                                      entry_mode="STAFF_ASSISTED", entered_by=ngo_user.id))

    for i in range(1, 4):
        db.session.add(FoodWastage(
            ngo_id=ngo.id, record_date=date.today() - timedelta(days=i),
            meal_name="DEMO Dal Rice", meals_prepared=100, meals_served=90 - i,
            leftover_qty=3, discarded_qty=1, unit="kg", reason="DEMO data"))
    db.session.commit()
    return True, (f"Demo data created. Logins end with {DEMO_DOMAIN} "
                  f"(ngo, donor, beneficiary), password: {DEMO_PASSWORD}")


def clear_demo():
    users = _demo_users()
    if not users:
        return False, "No demo data found."
    ids = [u.id for u in users]
    ngos = Ngo.query.filter(Ngo.user_id.in_(ids)).all()
    ngo_ids = [n.id for n in ngos]
    if ngo_ids:
        menu_ids = [m.id for m in Menu.query.filter(Menu.ngo_id.in_(ngo_ids)).all()]
        for model in (Vote, MealPreference, MealFeedback):
            if menu_ids:
                model.query.filter(model.menu_id.in_(menu_ids)).delete(synchronize_session=False)
        FoodWastage.query.filter(FoodWastage.ngo_id.in_(ngo_ids)).delete(synchronize_session=False)
        FoodRequest.query.filter(FoodRequest.ngo_id.in_(ngo_ids)).delete(synchronize_session=False)
        Donation.query.filter(Donation.ngo_id.in_(ngo_ids)).delete(synchronize_session=False)
        for m in Menu.query.filter(Menu.ngo_id.in_(ngo_ids)).all():
            m.final_option_id = None
        db.session.flush()
        for m in Menu.query.filter(Menu.ngo_id.in_(ngo_ids)).all():
            db.session.delete(m)
        BeneficiaryProfile.query.filter(BeneficiaryProfile.ngo_id.in_(ngo_ids)).delete(
            synchronize_session=False)
    donor_ids = [d.id for d in DonorProfile.query.filter(DonorProfile.user_id.in_(ids)).all()]
    if donor_ids:
        Donation.query.filter(Donation.donor_id.in_(donor_ids)).delete(synchronize_session=False)
    DonorProfile.query.filter(DonorProfile.user_id.in_(ids)).delete(synchronize_session=False)
    Ngo.query.filter(Ngo.user_id.in_(ids)).delete(synchronize_session=False)
    BeneficiaryProfile.query.filter(BeneficiaryProfile.user_id.in_(ids)).delete(
        synchronize_session=False)
    User.query.filter(User.id.in_(ids)).delete(synchronize_session=False)
    db.session.commit()
    return True, "Demo data removed."


def main():
    commands = ("create-admin", "seed-demo", "clear-demo")
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        print("Usage: python manage.py [create-admin | seed-demo | clear-demo]")
        sys.exit(1)

    app = create_app()
    with app.app_context():
        cmd = sys.argv[1]
        if cmd == "create-admin":
            email = input("Admin email: ")
            full_name = input("Full name: ")
            password = getpass.getpass("Password (hidden): ")
            confirm = getpass.getpass("Confirm password: ")
            if password != confirm:
                print("Passwords do not match.")
                sys.exit(1)
            ok, message = create_admin(email, full_name, password)
        elif cmd == "seed-demo":
            ok, message = seed_demo()
        else:
            ok, message = clear_demo()
        print(message)
        sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()