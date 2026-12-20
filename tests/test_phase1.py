def test_home_page_loads(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"FoodBridge" in response.data


def test_health_endpoint(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json()["status"] == "ok"


def test_unknown_page_returns_404(client):
    assert client.get("/does-not-exist").status_code == 404