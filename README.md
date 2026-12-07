# Meridian IT Service Desk (prototype)

React + Vite frontend, FastAPI backend.

## Run (PowerShell, two terminals, from this folder)

    cd backend; python -m venv .venv; .venv\Scripts\pip install -r requirements.txt; .venv\Scripts\python -m uvicorn app.main:app --port 8000

    cd frontend; npm install; npm run dev

Open http://localhost:5173

## Test

    cd backend; .venv\Scripts\python -m pytest -q

## Prototype stand-ins

| Prototype | Production replacement |
|---|---|
| Keyword matching and rules (`backend/app/engine.py`) | Copilot Studio replacement: LLM and search over approved knowledge |
| `knowledge.json` sample articles | Approved Azure and M365 knowledge base |
| SQLite (`store.py`) | SharePoint lists or an ITSM tool |
| Email intake form, "Sent (simulated)" | Outlook mailbox via Microsoft Graph |
| Typed name and email | Microsoft Entra ID sign-in and agent roles |

There is no authentication. Do not expose it beyond your own machine or enter real customer data.

Chat shows approved article steps directly to the user. Email replies need human approval.
Confirm that this difference is acceptable.
