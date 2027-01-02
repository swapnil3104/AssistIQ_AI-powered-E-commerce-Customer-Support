# AssistIQ — AI-Powered E-commerce Customer Support

AssistIQ is an AI-powered customer support platform that combines order-aware hybrid intent orchestration, Advanced RAG (with automatic policy syncing and BM25 fallback), support ticket management, and human-agent escalation with source-backed responses.

## Key Features

- **Auto-Synced Policy Knowledge Base (`backend/policies/`):** All Markdown policy files in `backend/policies/` (excluding `README.md`) are automatically hashed, chunked, and synced into `supportrag.db` (`documents` and `document_chunks`) on startup and every 2 seconds. Adding, editing, or deleting a `.md` file updates the database and chatbot answers automatically.
- **Order-Aware Hybrid Chat:** Routes order, item, delivery, cancellation, and refund queries to `commerce_demo.db`, escalations to `TicketService`, and policy questions to RAG (ChromaDB + Ollama) with immediate fallback to DB-backed BM25 search when ChromaDB is offline.
- **Role-Based Portals:** Dedicated views for **Customer**, **Agent**, and **Admin** roles with cross-customer isolation.

## Demo Login Credentials

> **Local development / demo only.** Do not use these credentials in production.

Seed the staff/base demo accounts and the 20 demo customer accounts from `backend/`:

```bash
cd backend
python scripts/seed_demo_users.py
python scripts/seed_demo_customers.py
python scripts/verify_demo_db.py
```

| Role | Username | Email | Password |
| :--- | :--- | :--- | :--- |
| Admin | `admin` | `admin@assistiq.local` | `AdminDemo123!` |
| Agent | `agent` | `agent@assistiq.local` | `AgentDemo123!` |
| Customer (base) | `customer` | `customer@assistiq.local` | `CustomerDemo123!` |
| Customer (demo w/ orders) | `rahul.sharma` | `rahul.sharma@example.com` | `BlinkitDemo@101` |

See [Docs/DEMO_CREDENTIALS.md](Docs/DEMO_CREDENTIALS.md) for all 20 seeded customer accounts and test scenarios.

## Quick Start

- **Backend (`http://127.0.0.1:8000`, Swagger UI at `/docs`):** see [backend/README.md](backend/README.md) (`uvicorn app.main:app --host 127.0.0.1 --port 8000`). ChromaDB defaults to port `8001` so it never collides with FastAPI.
- **Frontend (`http://127.0.0.1:5173`):** run `npm install && npm run dev` in `frontend/`.
- **Tests:** from `backend/`, run `pytest tests -v`.

## Documentation

- [Docs/PROJECT_WALKTHROUGH.md](Docs/PROJECT_WALKTHROUGH.md) — End-to-end codebase walkthrough (backend, frontend, databases, flows)
- [Docs/Architecture.md](Docs/Architecture.md) — System architecture, module boundaries, policy sync, and retrieval pipeline
- [Docs/PRD.md](Docs/PRD.md) — Product requirements and live knowledge base inventory
- [Docs/DEMO_CREDENTIALS.md](Docs/DEMO_CREDENTIALS.md) — Seeded databases, 20 demo customers, and walkthrough scenarios
- [backend/policies/README.md](backend/policies/README.md) — Policy document directory overview
