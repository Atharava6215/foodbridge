"""Business rules for menus and polls.

Status flow: draft -> voting_open -> closed -> finalized.
Votes are only a preference indicator. The NGO decides the final menu.
Voting times are treated as local (server) time.
"""
from datetime import datetime

from sqlalchemy import func

from app.extensions import db
from app.models import Menu, MenuOption, MenuStatus, Vote
from app.services.audit_service import log_action


def now_local():
    return datetime.now()


def create_menu(ngo, title, menu_date, meal_type, poll_question,
                voting_start, voting_end, option_names):
    menu = Menu(ngo_id=ngo.id, title=title.strip(), menu_date=menu_date,
                meal_type=meal_type, poll_question=poll_question.strip(),
                voting_start=voting_start, voting_end=voting_end,
                status=MenuStatus.DRAFT)
    for name in option_names:
        menu.options.append(MenuOption(name=name))
    db.session.add(menu)
    db.session.flush()
    log_action("menu_created", "menu", menu.id, menu.title)
    db.session.commit()
    return menu


def open_poll(menu):
    if menu.status != MenuStatus.DRAFT:
        return False, "Only a draft poll can be opened."
    if len(menu.options) < 2:
        return False, "A poll needs at least 2 options."
    if menu.voting_end <= now_local():
        return False, "The voting end time has already passed. Create a new menu."
    menu.status = MenuStatus.VOTING_OPEN
    log_action("poll_opened", "menu", menu.id)
    db.session.commit()
    return True, "Voting is now open."


def close_poll(menu):
    if menu.status != MenuStatus.VOTING_OPEN:
        return False, "Only an open poll can be closed."
    menu.status = MenuStatus.CLOSED
    log_action("poll_closed", "menu", menu.id)
    db.session.commit()
    return True, "Voting closed."


def finalize_menu(menu, option_id, note=None):
    if menu.status != MenuStatus.CLOSED:
        return False, "Close the poll before choosing the final menu."
    option = next((o for o in menu.options if o.id == option_id), None)
    if option is None:
        return False, "Please choose one of this menu's options."
    menu.final_option_id = option.id
    menu.final_note = (note or "").strip()[:255] or None
    menu.status = MenuStatus.FINALIZED
    log_action("menu_finalized", "menu", menu.id, option.name)
    db.session.commit()
    return True, f"Final menu recorded: {option.name}."


def poll_results(menu):
    """Returns (rows, total_votes). Each row: option, votes, percent."""
    counts = dict(
        db.session.query(Vote.option_id, func.count(Vote.id))
        .filter(Vote.menu_id == menu.id).group_by(Vote.option_id).all()
    )
    total = sum(counts.values())
    rows = []
    for opt in menu.options:
        v = counts.get(opt.id, 0)
        rows.append({"option": opt, "votes": v,
                     "percent": round(v * 100 / total, 1) if total else 0.0})
    return rows, total