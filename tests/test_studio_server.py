"""Studio sunucusu: yalnızca bu bilgisayara ve kendi sayfasına yanıt verir."""

import json

import pytest

from blindlab.studio.server import open_server
from studio_client import opened

JSON = "application/json"


@pytest.fixture
def client(tmp_path):
    with opened(tmp_path / "deneyler") as client:
        yield client


def test_server_listens_only_on_this_computer(client):
    server = open_server(client.studio, client.port)  # kapı dolu, başka kapıya geçer
    try:
        assert server.server_address[0] == "127.0.0.1" and server.server_port != client.port
    finally:
        server.server_close()


@pytest.mark.parametrize(
    "headers",
    [
        {"Host": "kotu.example"},
        {"Origin": "https://kotu.example"},
        {"Origin": "null"},
        {"Sec_Fetch_Site": "cross-site"},
        {"Sec_Fetch_Site": "same-site"},
    ],
)
def test_other_sites_can_neither_read_nor_write(client, headers):
    assert client.raw("GET", "/api/experiments", **headers)[0] == 403
    body = json.dumps({"template": "merhaba", "name": "kacak"})
    status, *_ = client.raw(
        "POST", "/api/experiments/create", body, **{"Content_Type": JSON} | headers
    )
    assert status == 403 and not (client.studio.library.folder / "kacak").exists()


def test_form_of_another_page_cannot_write(client):
    """Tarayıcı, ön izin sormadan yalnızca bu tür istekleri başka siteye gönderebilir."""
    body = json.dumps({"template": "merhaba", "name": "kacak"})
    for kind in ("text/plain", "application/x-www-form-urlencoded"):
        assert client.raw("POST", "/api/experiments/create", body, Content_Type=kind)[0] == 403


def test_link_from_another_page_may_open_the_studio_itself(client):
    status, _, page = client.raw("GET", "/", Sec_Fetch_Site="cross-site")
    assert status == 200 and b"<title>Blindlab Studio</title>" in page


@pytest.mark.parametrize(
    "path", ["/../server.py", "/%2e%2e/server.py", "/js/../../server.py", "/yok.js", "/js", "//etc"]
)
def test_static_files_stay_inside_their_folder(client, path):
    assert client.raw("GET", path)[0] == 404


def test_page_loads_nothing_from_outside_and_theme_works_without_the_server(client):
    status, headers, content = client.raw("GET", "/")
    page = content.decode()
    assert status == 200 and "default-src 'none'" in headers["Content-Security-Policy"]
    assert 'id="theme"' in page and "http" not in page.replace("http-equiv", "")
    for path in ("/theme.css", "/css/studio.css", "/js/app.js"):
        assert client.raw("GET", path)[0] == 200


def test_unknown_experiment_and_broken_requests_are_refused(client, capsys):
    assert client.get(f"experiments/{'0' * 12}/draft")[0] == 400
    assert client.get("experiments/..%2f..%2fetc/draft")[0] == 404
    assert client.post("experiments/open")[0] == 400  # eksik alan
    assert client.raw("POST", "/api/experiments/open", "{", Content_Type=JSON)[0] == 400
    assert client.raw("POST", "/api/experiments/open", "[]", Content_Type=JSON)[0] == 400


def test_new_experiment_is_edited_checked_and_saved(client):
    key = client.post("experiments/create", template="merhaba", name="ilk")[1]["id"]
    draft = client.get(f"experiments/{key}/draft")[1]
    assert draft["name"] == "ilk" and [task["id"] for task in draft["tasks"]] == ["selam"]
    form = draft["form"] | {"repeats": 3}
    checked = client.post(f"experiments/{key}/draft/check", form=form, prompts={})[1]
    assert checked["plan"][0].endswith("= 6 koşu") and checked["problem"] is None
    broken = client.post(f"experiments/{key}/draft/check", form=form | {"repeats": 0}, prompts={})
    assert "repeats" in broken[1]["problem"]
    saved = client.post(
        f"experiments/{key}/draft", version=draft["version"], form=form, prompts={"selam": "yeni"}
    )
    assert saved[1]["form"]["repeats"] == 3 and saved[1]["tasks"][0]["prompt"] == "yeni"
    stale = client.post(f"experiments/{key}/draft", version=draft["version"], form=form, prompts={})
    assert stale[0] == 400 and "kaydedilmedi" in stale[1]["error"]


def test_warnings_are_known_before_anything_runs(client):
    key = client.post("experiments/create", template="ajanlar", name="gercek")[1]["id"]
    draft = client.get(f"experiments/{key}/draft")[1]
    draft["form"]["judge"]["compare_failed"] = True
    checked = client.post(f"experiments/{key}/draft/check", form=draft["form"], prompts={})[1]
    shown = "\n".join(checked["warnings"])
    for expected in ("Kota veya API ücreti", "sağlayıcısına gönderilir", "maliyetini artırır"):
        assert expected in shown
    assert "aynı model ailesinden" in shown
    status = client.get(f"experiments/{key}/run")[1]
    assert {run["state"] for run in status["runs"]} == {"waiting"} and status["session"] is None
    assert client.get(f"experiments/{key}/results")[1]["html"] == ""
