"""MSS Support Agent prototype API.

The only protection is one shared passcode (APP_PASSCODE). There are no user accounts.
"""
import os
import re
import secrets
import uuid

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from . import engine, store

app = FastAPI(title="MSS Support Agent (prototype)")

@app.middleware("http")
async def require_passcode(request: Request, call_next):
    passcode = os.environ.get("APP_PASSCODE", "")
    if not passcode and os.environ.get("VERCEL"):
        # Never serve ticket data openly on a public deployment
        return JSONResponse({"detail": "APP_PASSCODE is not set"}, status_code=503)
    given = request.headers.get("x-passcode", "")
    if passcode and not secrets.compare_digest(given.encode(), passcode.encode()):
        return JSONResponse({"detail": "Passcode required"}, status_code=401)
    return await call_next(request)


SESSIONS: dict[str, dict] = {}
FIXED, NEXT, HUMAN = "That fixed it", "Still not working", "Talk to a human"
EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class Person(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(pattern=EMAIL_PATTERN, max_length=200)


class ChatIn(Person):
    sessionId: str | None = None
    message: str = Field(min_length=1, max_length=2000)
    state: dict | None = None  # echoed back by the client


class EmailIn(Person):
    company: str = Field(default="", max_length=100)
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=5000)


class Decision(BaseModel):
    approved: bool
    approver: str = Field(min_length=1, max_length=100)
    draft: str | None = Field(default=None, max_length=8000)


def new_ticket(person: Person, *, channel, subject, details, priority, article, status, company="", **audit):
    ticket = {
        "channel": channel, "customerName": person.name, "customerEmail": person.email, "company": company,
        "subject": subject, "details": details, "priority": priority,
        "area": article["area"] if article else "Unclassified", "status": status, "followUps": [], "draft": None,
        # Audit log fields agreed in the requirements document
        "aiProcessingStatus": "Completed", "knowledgeMatch": article["id"] if article else "No match",
        "approvalStatus": "Not required", "approvedBy": "", "escalationStatus": "Not escalated",
        "escalatedTo": "", "emailStatus": "Not sent", "remarks": "",
    }
    ticket.update(audit)
    return store.create(ticket)


def reply(session_id, text, options=(), **extra):
    session = SESSIONS.get(session_id, {})
    state = {k: session[k] for k in ("issue", "article", "step", "transcript") if k in session}
    return {"sessionId": session_id, "reply": text, "options": list(options), "state": state, **extra}


def restore(state: dict | None) -> dict:
    """Rebuild a conversation when a different serverless instance gets the request."""
    state = state or {}
    transcript = state.get("transcript")
    session = {"transcript": [str(x)[:2100] for x in transcript[-30:]] if isinstance(transcript, list) else []}
    if isinstance(state.get("issue"), str):
        session["issue"] = state["issue"][:2000]
    article, step = state.get("article"), state.get("step")
    if "issue" in session and article in engine.BY_ID and isinstance(step, int) \
            and 0 <= step < len(engine.BY_ID[article]["steps"]):
        session.update(article=article, step=step)
    return session


def escalate(session_id, session, body: ChatIn, reason: str):
    transcript = "\n".join(session["transcript"])
    article = engine.BY_ID.get(session.get("article"))
    priority = engine.classify(session["issue"])
    ticket = new_ticket(
        body, channel="Chat", subject=session["issue"][:80], details=transcript, priority=priority,
        article=article, status="Escalated", escalationStatus="Escalated",
        escalatedTo="L1 Support Queue" if priority in ("P3", "P4") else "L2 Support Queue", remarks=reason)
    session.clear()
    session.update(ticket=ticket["ticketNumber"], transcript=[])
    return reply(session_id, f"{reason}. I've raised ticket {ticket['ticketNumber']} ({priority}) with the "
                             f"{ticket['escalatedTo']}, including our conversation.",
                 ticketNumber=ticket["ticketNumber"])


def step_reply(session_id, session):
    article = engine.BY_ID[session["article"]]
    index = session["step"]
    return reply(session_id, f"Step {index + 1} of {len(article['steps'])}: {article['steps'][index]}",
                 [FIXED, NEXT, HUMAN], source=f"{article['id']} · {article['title']}")


@app.post("/api/chat")
def chat(body: ChatIn):
    session_id = body.sessionId or uuid.uuid4().hex
    session = SESSIONS.get(session_id)
    if session is None:
        session = SESSIONS[session_id] = restore(body.state)
    message = body.message.strip()
    session["transcript"].append(f"User: {message}")

    quoted = re.search(r"\bMSS-\d+\b", message, re.I)
    if quoted:
        ticket = store.get(quoted.group())
        # Only the ticket owner may see or add to it
        if not ticket or ticket["customerEmail"].lower() != body.email.lower():
            return reply(session_id, f"I couldn't find {quoted.group().upper()} under your email address.")
        ticket["followUps"].append({"at": store.now(), "text": message})
        store.save(ticket)
        return reply(session_id, f"{ticket['ticketNumber']} is '{ticket['status']}' ({ticket['priority']}). "
                                 "I've added your message to it.")

    if session.get("article"):
        if message == FIXED:
            article = engine.BY_ID[session["article"]]
            ticket = new_ticket(body, channel="Chat", subject=session["issue"][:80],
                                details="\n".join(session["transcript"]), priority=engine.classify(session["issue"]),
                                article=article, status="Resolved by bot")
            session.clear()
            session["transcript"] = []
            return reply(session_id, f"Glad that worked. I've logged it as {ticket['ticketNumber']} (resolved).",
                         ticketNumber=ticket["ticketNumber"])
        if message == HUMAN:
            return escalate(session_id, session, body, "You asked for a person")
        if message == NEXT:
            session["step"] += 1
            if session["step"] >= len(engine.BY_ID[session["article"]]["steps"]):
                return escalate(session_id, session, body, "The approved steps did not resolve the issue")
            return step_reply(session_id, session)

    if message == HUMAN:
        session.setdefault("issue", "User asked to talk to a human")
        return escalate(session_id, session, body, "You asked for a person")

    session["issue"] = message
    session.pop("article", None)
    if engine.classify(message) in ("P1", "P2"):
        return escalate(session_id, session, body, "This looks high impact, so it needs a person straight away")
    article = engine.find_article(message)
    if article:
        session.update(article=article["id"], step=0)
        return step_reply(session_id, session)
    if re.fullmatch(r"(hi|hello|hey|thanks|thank you)[\s!.]*", message, re.I):
        return reply(session_id, "Hello! Tell me what's going wrong, for example 'Outlook is not receiving email'.")
    return reply(session_id, "I don't have an approved article for that, so I won't guess. "
                             "Add more detail, or I can pass it to a person.", [HUMAN])


@app.post("/api/email")
def email(body: EmailIn):
    """Simulates the support-mailbox workflow."""
    text = f"{body.subject}\n{body.body}"
    quoted = re.search(r"\bMSS-\d+\b", text, re.I)
    if quoted:
        ticket = store.get(quoted.group())
        if ticket and ticket["customerEmail"].lower() == body.email.lower():
            ticket["followUps"].append({"at": store.now(), "text": body.body})
            return {"action": "updated", "ticket": store.save(ticket)}

    priority = engine.classify(text)
    article = engine.find_article(text)
    extra = {}
    if priority in ("P1", "P2") or not article:
        status = "Manual handling"
        extra = {"escalationStatus": "Escalated",
                 "escalatedTo": "L2 Support Queue" if priority in ("P1", "P2") else "L1 Support Queue",
                 "remarks": "High priority" if priority in ("P1", "P2") else "No matching knowledge article"}
    else:
        status = "Awaiting approval"
        steps = "\n".join(f"{i}. {s}" for i, s in enumerate(article["steps"], 1))
        extra = {"approvalStatus": "Pending",
                 "draft": f"Hello {body.name},\n\nThank you for contacting support. Please try the following "
                          f"({article['title']}):\n\n{steps}\n\nReply to this email if the issue continues.\n\n"
                          "Regards,\nMeridian Support"}
    ticket = new_ticket(body, channel="Email", company=body.company, subject=body.subject, details=body.body,
                        priority=priority, article=article, status=status, **extra)
    return {"action": "created", "ticket": ticket}


@app.get("/api/tickets")
def tickets():
    return store.all_tickets()


@app.post("/api/tickets/{ticket_number}/decision")
def decide(ticket_number: str, body: Decision):
    with store.LOCK:
        ticket = store.get(ticket_number)
        if not ticket:
            raise HTTPException(404, "Ticket not found")
        if ticket["approvalStatus"] != "Pending":
            raise HTTPException(409, "This ticket is not awaiting approval")
        ticket["approvedBy"] = body.approver
        if body.approved:
            ticket["draft"] = body.draft or ticket["draft"]
            ticket.update(approvalStatus="Approved", status="Response sent", emailStatus="Sent (simulated)")
        else:
            ticket.update(approvalStatus="Rejected", status="Manual handling", escalationStatus="Escalated",
                          escalatedTo="L1 Support Queue")
        return store.save(ticket)


@app.get("/api/metrics")
def metrics():
    items = store.all_tickets()
    chats = [t for t in items if t["channel"] == "Chat"]
    resolved = sum(t["status"] == "Resolved by bot" for t in chats)
    return {
        "total": len(items),
        "resolvedByBot": resolved,
        "deflectionRate": round(100 * resolved / len(chats)) if chats else 0,
        "escalated": sum(t["escalationStatus"] == "Escalated" for t in items),
        "pendingApproval": sum(t["approvalStatus"] == "Pending" for t in items),
    }


@app.get("/api/knowledge")
def knowledge():
    return engine.ARTICLES
