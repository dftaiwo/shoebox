import pytest
from fastapi.testclient import TestClient

from shoebox import app as app_module

from .conftest import INBOX, receipt


@pytest.fixture
def client(db, scripted, monkeypatch):
    monkeypatch.setattr(app_module, "INBOUND_TOKEN", "s3cret")
    monkeypatch.setattr(app_module, "ALLOWED", {"femi@example.com"})
    scripted(receipt())
    return TestClient(app_module.app)


RAW = {"content-type": "message/rfc822"}


def test_inbound_needs_the_token(client):
    eml = (INBOX / "r30.eml").read_bytes()
    assert (
        client.post("/inbound/email", content=eml, headers=RAW).status_code
        == 403
    )
    ok = client.post("/inbound/email?token=s3cret", content=eml, headers=RAW)
    assert ok.status_code == 200 and ok.json()["status"] == "stored"


def test_sendgrid_raw_mode_field(client):
    eml = (INBOX / "r41.eml").read_text()
    res = client.post(
        "/inbound/email?token=s3cret",
        data={"email": eml},
        files={"unused": ("x", b"")},
    )
    assert res.status_code == 200


def test_auto_forward_passes_on_x_forwarded_for(client):
    res = client.post(
        "/inbound/email?token=s3cret",
        headers=RAW,
        content=(INBOX / "r33.eml").read_bytes(),
    )
    assert res.status_code == 200


def test_unknown_sender_is_refused(client):
    eml = (
        (INBOX / "r30.eml")
        .read_bytes()
        .replace(b"femi@example.com", b"someone@else.example")
    )
    res = client.post("/inbound/email?token=s3cret", content=eml, headers=RAW)
    assert res.status_code == 403


def test_upload_and_list(client):
    res = client.post(
        "/receipts",
        files={
            "file": ("r20.png", (INBOX / "r20.png").read_bytes(), "image/png")
        },
    )
    assert res.json()["status"] == "stored"
    [row] = client.get("/api/receipts").json()
    assert row["merchant"] == "Brew & Co. Coffee"
    assert client.get(f"/receipts/{row['id']}/file").content[:4] == (b"\x89PNG")


def test_upload_rejects_text(client):
    res = client.post(
        "/receipts", files={"file": ("a.txt", b"hi", "text/plain")}
    )
    assert res.status_code == 415
