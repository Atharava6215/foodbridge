from manage import create_admin
from app.models import AuditLog, Role, User


def test_create_admin_success(app):
    with app.app_context():
        ok, _ = create_admin("boss@example.com", "Boss", "StrongPass123")
        assert ok
        user = User.query.filter_by(email="boss@example.com").first()
        assert user.role == Role.ADMIN
        assert user.password_hash != "StrongPass123"
        assert AuditLog.query.filter_by(action="admin_created_via_cli").count() == 1


def test_create_admin_rejects_weak_password(app):
    with app.app_context():
        ok, _ = create_admin("boss@example.com", "Boss", "short1")
        assert not ok
        assert User.query.count() == 0


def test_create_admin_rejects_duplicate(app):
    with app.app_context():
        assert create_admin("boss@example.com", "Boss", "StrongPass123")[0]
        assert not create_admin("boss@example.com", "Boss2", "StrongPass456")[0]
        assert User.query.count() == 1


def test_admin_can_login_and_open_panel(app, client):
    with app.app_context():
        create_admin("boss@example.com", "Boss", "StrongPass123")
    client.post("/auth/login", data={"email": "boss@example.com", "password": "StrongPass123"})
    assert client.get("/admin/").status_code == 200
    