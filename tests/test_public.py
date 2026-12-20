def test_landing_has_sections(client):
    r = client.get("/")
    assert r.status_code == 200
    for text in (b"Share Food", b"About Us", b"How It Works", b"Our Mission",
                 b"NGO Participation", b"Contact"):
        assert text in r.data


def test_landing_shows_login_register_when_anonymous(client):
    r = client.get("/")
    assert b"/auth/login" in r.data and b"/auth/register" in r.data


def test_css_served(client):
    r = client.get("/static/css/style.css")
    assert r.status_code == 200
    assert b"--fb-green" in r.data