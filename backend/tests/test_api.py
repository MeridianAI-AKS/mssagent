import os
import tempfile

os.environ["MSS_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

client = TestClient(app)
ME = {"name": "Asha", "email": "asha@example.com"}


def chat(message, sid=None, **who):
    return client.post("/api/chat", json={**ME, **who, "message": message, "sessionId": sid}).json()


def mail(subject, body):
    return client.post("/api/email", json={**ME, "subject": subject, "body": body}).json()


def test_guided_fix_is_logged_as_resolved():
    first = chat("Outlook is not receiving email")
    assert first["source"].startswith("KB-M365-003")
    done = chat("That fixed it", first["sessionId"])
    assert done["ticketNumber"].startswith("MSS-")


def test_exhausted_steps_escalate():
    r = chat("my vpn will not connect")
    for _ in range(4):
        r = chat("Still not working", r["sessionId"])
    assert "ticketNumber" in r


def test_unknown_issue_is_not_guessed():
    r = chat("the coffee machine is broken")
    assert "source" not in r and r["options"] == ["Talk to a human"]


def test_outage_goes_straight_to_a_person():
    assert "(P1)" in chat("Everyone is unable to access Outlook, no workaround")["reply"]


def test_other_users_cannot_read_a_ticket():
    number = mail("VPN", "vpn will not connect")["ticket"]["ticketNumber"]
    assert "couldn't find" in chat(number, email="other@example.com")["reply"]


def test_email_needs_approval_and_follow_up_does_not_duplicate():
    ticket = mail("Password", "I forgot my password")["ticket"]
    assert ticket["approvalStatus"] == "Pending" and ticket["emailStatus"] == "Not sent"
    follow = mail(f"RE: {ticket['ticketNumber']}", "still stuck")
    assert follow["action"] == "updated"
    url = f"/api/tickets/{ticket['ticketNumber']}/decision"
    sent = client.post(url, json={"approved": True, "approver": "Lead"}).json()
    assert sent["emailStatus"] == "Sent (simulated)"
    assert client.post(url, json={"approved": True, "approver": "Lead"}).status_code == 409


def test_rejected_or_unmatched_is_never_sent():
    t = mail("Password", "reset password please")["ticket"]
    r = client.post(f"/api/tickets/{t['ticketNumber']}/decision", json={"approved": False, "approver": "Lead"}).json()
    assert r["emailStatus"] == "Not sent"
    assert mail("Printer", "the printer is jammed")["ticket"]["draft"] is None


def test_passcode_is_enforced(monkeypatch):
    monkeypatch.setenv("APP_PASSCODE", "demo-test")
    assert client.get("/api/tickets").status_code == 401
    assert client.get("/api/tickets", headers={"X-Passcode": "demo-test"}).status_code == 200


def test_vercel_without_passcode_is_closed(monkeypatch):
    monkeypatch.delenv("APP_PASSCODE", raising=False)
    monkeypatch.setenv("VERCEL", "1")
    assert client.get("/api/tickets").status_code == 503


def test_conversation_survives_a_new_instance():
    from app.main import SESSIONS
    first = chat("my vpn will not connect")
    SESSIONS.clear()
    body = {**ME, "message": "Still not working", "sessionId": first["sessionId"], "state": first["state"]}
    assert client.post("/api/chat", json=body).json()["reply"].startswith("Step 2 of 4")
