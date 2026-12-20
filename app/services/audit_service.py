"""Audit trail helper. The caller commits the session."""
from flask import has_request_context, request
from flask_login import current_user

from app.extensions import db
from app.models import AuditLog


def log_action(action, entity_type=None, entity_id=None, details=None):
    in_request = has_request_context()
    user_id = current_user.id if in_request and current_user.is_authenticated else None
    ip = request.remote_addr if in_request else None
    db.session.add(AuditLog(user_id=user_id, action=action, entity_type=entity_type,
                            entity_id=entity_id, details=(details or "")[:500] or None,
                            ip_address=ip))