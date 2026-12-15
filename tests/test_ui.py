import re


def test_index_page(client):
    r = client.get("/")
    assert r.status_code == 200
    assert '<div id="app">' in r.text
    assert 'rel="icon"' in r.text


def test_static_assets(client):
    html = client.get("/").text
    m = re.search(r'src="(/static/assets/[^"]+\.js)"', html)
    assert m, html
    assert client.get(m.group(1)).status_code == 200
    css = re.search(r'href="(/static/assets/[^"]+\.css)"', html)
    assert css
    assert client.get(css.group(1)).status_code == 200
    assert client.get("/static/logo.svg").status_code == 200
    assert client.get("/static/favicon.svg").status_code == 200


def test_healthz(client):
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}
