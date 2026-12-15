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
    js = client.get(m.group(1))
    assert js.status_code == 200
    assert "X-CSRF-Token" in js.text
    assert "上传进度" in js.text
    assert "上传文件" in js.text
    assert "新建文件夹" in js.text
    assert "拖入文件" in js.text
    assert "上传时间" in js.text
    assert "压缩包" in js.text
    assert "修改密码" in js.text
    assert "修改用户名" in js.text
    assert "用户管理" in js.text
    assert "存储空间" in js.text
    assert "创建账号" in js.text
    assert "生成激活码" in js.text
    assert "复制链接" in js.text
    assert "重命名" in js.text
    assert "预览" in js.text
    assert "退出其他设备" in js.text
    assert "审计日志" in js.text
    assert "重置密码" in js.text
    assert "文件管理" not in js.text
    assert "清空全部文件" in js.text
    assert 'aria-label="设置"' in js.text or "设置" in js.text
    css = re.search(r'href="(/static/assets/[^"]+\.css)"', html)
    assert css
    assert client.get(css.group(1)).status_code == 200
    assert client.get("/static/logo.svg").status_code == 200
    assert client.get("/static/favicon.svg").status_code == 200
    assert client.get("/static/share-countdown.js").status_code == 200


def test_healthz(client):
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}
