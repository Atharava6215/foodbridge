"""Wastage records and summaries. Leftovers are NOT treated as safe food for donation."""
from collections import OrderedDict
from datetime import date, timedelta

from app.extensions import db
from app.models import FoodWastage
from app.services.audit_service import log_action


def add_record(ngo, record_date, meal_name, prepared, served, leftover, discarded, unit, reason):
    r = FoodWastage(ngo_id=ngo.id, record_date=record_date, meal_name=meal_name.strip(),
                    meals_prepared=prepared, meals_served=served,
                    leftover_qty=leftover, discarded_qty=discarded, unit=unit,
                    reason=(reason or "").strip()[:255] or None)
    db.session.add(r)
    db.session.flush()
    log_action("wastage_recorded", "wastage", r.id, r.meal_name)
    db.session.commit()
    return r


def wastage_percent(prepared, served):
    """Share of prepared meals that were not served."""
    if not prepared:
        return 0.0
    return round((prepared - served) * 100 / prepared, 1)


def summary(ngo, days=30):
    since = date.today() - timedelta(days=days)
    rows = (FoodWastage.query.filter(FoodWastage.ngo_id == ngo.id,
                                     FoodWastage.record_date >= since)
            .order_by(FoodWastage.record_date).all())
    prepared = sum(r.meals_prepared for r in rows)
    served = sum(r.meals_served for r in rows)

    daily = OrderedDict()
    monthly = OrderedDict()
    demand = OrderedDict()
    for r in rows:
        key = r.record_date.isoformat()
        d = daily.setdefault(key, {"prepared": 0, "served": 0, "leftover": 0.0})
        d["prepared"] += r.meals_prepared
        d["served"] += r.meals_served
        d["leftover"] += float(r.leftover_qty)
        month = r.record_date.strftime("%Y-%m")
        monthly[month] = monthly.get(month, 0) + (r.meals_prepared - r.meals_served)
        demand[key] = demand.get(key, 0) + r.meals_served
    return {"total_prepared": prepared, "total_served": served,
            "unserved": prepared - served, "percent": wastage_percent(prepared, served),
            "daily": daily, "monthly": monthly, "demand": demand}