def test_index_page(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "<html" in r.text


def test_static_js(client):
    r = client.get("/static/app.js")
    assert r.status_code == 200


def test_healthz(client):
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}
