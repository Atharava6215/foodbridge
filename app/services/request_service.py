"""Food requests posted by NGOs."""
from datetime import date

from app.extensions import db
from app.models import FoodRequest, RequestStatus
from app.services.audit_service import log_action


def create_request(ngo, category_id, item_name, quantity, unit, priority, required_by, notes):
    r = FoodRequest(ngo_id=ngo.id, category_id=category_id, item_name=item_name.strip(),
                    quantity=quantity, unit=unit, priority=priority,
                    required_by=required_by, notes=(notes or "").strip() or None,
                    status=RequestStatus.OPEN)
    db.session.add(r)
    db.session.flush()
    log_action("request_created", "food_request", r.id, r.item_name)
    db.session.commit()
    return r


def set_status(req, ngo, new_status):
    if req.ngo_id != ngo.id:
        return False, "Request not found."
    if req.status != RequestStatus.OPEN:
        return False, "Only an open request can be changed."
    req.status = new_status
    log_action(f"request_{new_status}", "food_request", req.id)
    db.session.commit()
    return True, f"Request marked {new_status}."


def open_requests_query():
    """Open requests whose required date has not passed."""
    return FoodRequest.query.filter(FoodRequest.status == RequestStatus.OPEN,
                                    FoodRequest.required_by >= date.today())