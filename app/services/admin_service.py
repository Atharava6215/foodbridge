"""Read-only numbers for the admin dashboard, overview pages and reports."""
from collections import OrderedDict

from sqlalchemy import func

from app.extensions import db
from app.models import (ApprovalStatus, Donation, DonationStatus, EntryMode, FoodRequest,
                        FoodWastage, MealFeedback, Menu, MenuStatus, Ngo, Vote)
from app.services.wastage_service import wastage_percent


def dashboard_extras():
    prepared = db.session.query(func.coalesce(func.sum(FoodWastage.meals_prepared), 0)).scalar()
    served = db.session.query(func.coalesce(func.sum(FoodWastage.meals_served), 0)).scalar()
    return {
        "votes": Vote.query.count(),
        "open_polls": Menu.query.filter_by(status=MenuStatus.VOTING_OPEN).count(),
        "wastage_percent": wastage_percent(int(prepared), int(served)),
    }


def donations_by_status():
    got = dict(db.session.query(Donation.status, func.count(Donation.id))
               .group_by(Donation.status).all())
    return [(s, got.get(s, 0)) for s in DonationStatus.ALL]


def donations_by_month():
    months = OrderedDict()
    rows = db.session.query(Donation.created_at).order_by(Donation.created_at).all()
    for (created,) in rows:
        key = created.strftime("%Y-%m")
        months[key] = months.get(key, 0) + 1
    return months


def ngo_activity():
    handled = (DonationStatus.ACCEPTED, DonationStatus.READY_FOR_PICKUP,
               DonationStatus.COLLECTED, DonationStatus.COMPLETED)
    rows = []
    for ngo in Ngo.query.filter_by(approval_status=ApprovalStatus.APPROVED).order_by(Ngo.org_name):
        prepared = (db.session.query(func.coalesce(func.sum(FoodWastage.meals_prepared), 0))
                    .filter(FoodWastage.ngo_id == ngo.id).scalar())
        served = (db.session.query(func.coalesce(func.sum(FoodWastage.meals_served), 0))
                  .filter(FoodWastage.ngo_id == ngo.id).scalar())
        rows.append({
            "ngo": ngo,
            "accepted": Donation.query.filter(Donation.ngo_id == ngo.id,
                                              Donation.status.in_(handled)).count(),
            "completed": Donation.query.filter_by(ngo_id=ngo.id,
                                                  status=DonationStatus.COMPLETED).count(),
            "requests": FoodRequest.query.filter_by(ngo_id=ngo.id).count(),
            "menus": Menu.query.filter_by(ngo_id=ngo.id).count(),
            "votes": Vote.query.join(Menu, Vote.menu_id == Menu.id)
                     .filter(Menu.ngo_id == ngo.id).count(),
            "prepared": int(prepared), "served": int(served),
            "wastage_percent": wastage_percent(int(prepared), int(served)),
        })
    return rows


def feedback_overview():
    total = MealFeedback.query.count()
    avg = db.session.query(func.avg(MealFeedback.rating)).scalar()
    got = dict(db.session.query(MealFeedback.rating, func.count(MealFeedback.id))
               .group_by(MealFeedback.rating).all())
    by_ngo = (db.session.query(Ngo.org_name, func.count(MealFeedback.id),
                               func.avg(MealFeedback.rating))
              .join(Menu, Menu.ngo_id == Ngo.id)
              .join(MealFeedback, MealFeedback.menu_id == Menu.id)
              .group_by(Ngo.id, Ngo.org_name).order_by(Ngo.org_name).all())
    return {"total": total, "average": round(float(avg), 2) if avg else 0,
            "ratings": [got.get(i, 0) for i in (1, 2, 3, 4, 5)],
            "by_ngo": [{"name": n, "count": c, "average": round(float(a), 2)}
                       for n, c, a in by_ngo]}


def voting_activity(limit=20):
    rows = []
    for m in Menu.query.order_by(Menu.created_at.desc(), Menu.id.desc()).limit(limit).all():
        rows.append({
            "menu": m,
            "votes": Vote.query.filter_by(menu_id=m.id).count(),
            "staff": Vote.query.filter_by(menu_id=m.id,
                                          entry_mode=EntryMode.STAFF_ASSISTED).count(),
        })
    return {"rows": rows,
            "total_votes": Vote.query.count(),
            "staff_votes": Vote.query.filter_by(entry_mode=EntryMode.STAFF_ASSISTED).count(),
            "menus": Menu.query.count(),
            "open_polls": Menu.query.filter_by(status=MenuStatus.VOTING_OPEN).count()}