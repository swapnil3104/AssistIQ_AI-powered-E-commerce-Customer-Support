# AssistIQ — Project Walkthrough

A practical guide through the entire **AssistIQ** codebase: how the backend, databases, auto-synced policy RAG, frontend portals, and tests fit together.

---

## 1. High-Level Overview

AssistIQ is an AI-powered e-commerce customer support platform built as a modular monolith:
- **Backend:** FastAPI (Python) serving REST APIs on `http://127.0.0.1:8000` (Swagger UI at `/docs`).
- **Frontend:** React + Vite + TypeScript + Tailwind CSS on `http://127.0.0.1:5173`.
- **Two Separate Databases (SQLite in local dev, PostgreSQL-compatible):**
  - `backend/supportrag.db` — Auth, users, conversations, messages, tickets, ticket comments, feedback, documents, document chunks, audit logs, and evaluation runs.
  - `backend/commerce_demo.db` — Demo e-commerce store data (customers, products, orders, order items, payments, refunds, delivery info).
- **Policy Knowledge Base (`backend/policies/`):** 8 Markdown policy files automatically hashed, chunked, synced into `supportrag.db`, and reloaded on change.
- **Hybrid Retrieval & Chat Orchestration:** Routes transactional questions to `commerce_demo.db`, complaints/escalations to `TicketService`, and policy questions to ChromaDB + Ollama RAG (defaulting ChromaDB to port `8001`) with instant fallback to DB-backed BM25 search when ChromaDB is unreachable.

```mermaid
flowchart LR
    U[Customer / Agent / Admin] --> FE["React + Vite\n(127.0.0.1:5173)"]
    FE --> API["FastAPI Backend\n(127.0.0.1:8000)"]
    API --> AUTH["Auth & RBAC"]
    API --> ORCH["Hybrid Intent Orchestrator"]
    ORCH --> COMM["commerce_demo.db\n(Orders, Delivery, Refunds)"]
    ORCH --> TKT["TicketService\n(supportrag.db)"]
    ORCH --> RAG["RAG Pipeline\n(ChromaDB :8001 + Ollama)"]
    ORCH --> BM25["DB-Backed BM25 Fallback\n(supportrag.db chunks)"]
    POL["backend/policies/*.md"] --> SYNC["policy_sync.py\n(startup + 2s watcher)"]
    SYNC --> SUP["supportrag.db\n(documents & document_chunks)"]
    SUP --> BM25
```

---

## 2. Project Structure

```text
AssistIQ_AI-powered-E-commerce-Customer-Support/
├── README.md                         # Quick start, demo login info, links
├── Docs/
│   ├── Architecture.md               # System design, pipeline, API & DB overview
│   ├── PRD.md                        # Product requirements & knowledge base list
│   ├── DEMO_CREDENTIALS.md           # 20 seeded demo customers & test scenarios
│   └── PROJECT_WALKTHROUGH.md        # This file
├── backend/
│   ├── policies/                     # Auto-synced Markdown policy documents (8 active + README)
│   ├── scripts/
│   │   ├── seed_demo_users.py        # Seeds base admin / agent / customer users
│   │   ├── seed_demo_customers.py    # Seeds 20 demo customers, orders, refunds, deliveries
│   │   └── verify_demo_db.py         # Verifies both DBs and prints credential/order summary
│   ├── tests/
│   │   ├── test_evaluation.py        # RAG evaluation dataset, metrics & CLI tests
│   │   ├── test_order_aware_chat.py  # Intent routing, cancellation guardrails, citations
│   │   ├── test_phase4_admin_agent.py# RBAC, agent queue, admin endpoints
│   │   ├── test_phase5_e2e_journeys.py # Full multi-step API E2E journeys & isolation
│   │   └── test_policy_sync.py       # Auto-sync add/edit/delete policy tests
│   ├── app/
│   │   ├── main.py                   # FastAPI app, CORS, security headers, lifespan startup
│   │   ├── api/                      # HTTP routers
│   │   ├── core/                     # Config, DB engines, security, rate limiting, audit, logging
│   │   ├── models/                   # SQLAlchemy ORM models (support + commerce)
│   │   ├── services/                 # Business logic (orchestrator, policy sync, memory, tickets)
│   │   ├── ingestion/                # Loaders, cleaner, chunker, ChromaDB indexer
│   │   ├── generation/               # Ollama LLM client & prompts
│   │   └── evaluation/               # Golden dataset, metrics, evaluators, runner, CLI
│   ├── supportrag.db                 # Auth/support/policy SQLite DB (local dev)
│   ├── commerce_demo.db              # Demo e-commerce SQLite DB (local dev)
│   └── requirements.txt
└── frontend/
    └── src/
        ├── App.tsx                   # React Router routes & ProtectedRoute RBAC wrapper
        ├── components/CustomerLayout.tsx
        ├── lib/                      # API client, auth, commerce, admin helpers
        └── features/                 # Auth, customer portal, chat, tickets, agent, admin views
```

---

## 3. Backend Deep Dive

### Startup Lifecycle (`backend/app/main.py`)
When `uvicorn app.main:app` starts, the `lifespan` handler runs:
1. **`ensure_order_code_columns()`** (`app/core/db.py`) — Safely adds nullable `order_code` columns to `conversations` and `tickets` on existing SQLite dev databases.
2. **`sync_policies_to_db(force=True)`** (`app/services/policy_sync.py`) — Parses `backend/policies/*.md` and populates `documents` & `document_chunks` in `supportrag.db`.
3. **Background Watcher (`_watch_policies_loop`)** — Polls `backend/policies/` every `policy_sync_interval_seconds` (default `2.0s`) and auto-syncs any added, edited, or deleted Markdown file.
4. **Middleware:** Explicit CORS allowlist, security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `HSTS` in non-debug), and safe exception handler hiding stack traces when `debug=False`.

### Databases & Models
- **Support DB (`backend/app/core/db.py`)**
  - `User` (`models/User.py`) — Authentication credentials, role (`customer` / `agent` / `admin`), active status.
  - `Conversation` (`models/Conversation.py`) — Owned by `user_id`, optional attached `order_code`, `status`, `summary`.
  - `Message` (`models/Message.py`) — Customer/assistant turns with `retrieval_trace_id`.
  - `Ticket` (`models/Ticket.py`) — Human-readable `ticket_number`, linked `conversation_id` and `order_code`, `category`, `priority`, `status`, assignment.
  - `TicketComment` (`models/TicketComment.py`) — Public customer replies vs internal agent notes.
  - `Document` & `DocumentChunk` (`models/Document.py`) — Knowledge base documents, version, active status, chunk text, section, token count, JSON metadata (`source`, `file_name`, `sha256`, `chunk_id`).
  - `Feedback`, `EvaluationRun`, `AuditLog`.
- **Commerce Demo DB (`backend/app/core/commerce_db.py`, `models/commerce.py`)**
  - `CustomerProfile` (linked via `auth_username` to `User.username`)
  - `Product`, `Order`, `OrderItem`, `Payment`, `Refund`, `DeliveryInfo`.

### API Routers (`backend/app/api/`)
| Router | Prefix / Responsibility |
|---|---|
| `routes_health.py` | `GET /health` health check |
| `routes_auth.py` | Registration, login (JWT bearer token), current user profile |
| `routes_commerce.py` | `/commerce/me`, `/commerce/orders`, order details, confirmed cancellation (`confirmed=true`), `/commerce/refunds` |
| `routes_chat.py` | `/chat/new-conversation`, `/chat/message`, `/chat/conversations`, `/chat/history/{id}`, `PATCH /chat/{id}/order`, isolation check |
| `routes_tickets.py` | Customer ticket list/details, agent queue updates, comments & internal notes |
| `admin_dashboard.py` | Admin overview stats, commerce & conversation views, RBAC-protected |
| `routes_evaluation.py` | Running & listing RAG evaluation runs |

### Core Services (`backend/app/services/`)
- **`policy_sync.py`** — Single source of truth for `backend/policies/`. Computes SHA-256 hashes, chunks Markdown by `#` / `##` / `###` headings, upserts into `documents` & `document_chunks`, bumps `version` on edits, marks removed files `inactive`, and rebuilds the in-memory BM25 index.
- **`intent_orchestrator.py`** — Classifies customer intent and routes each turn:
  - Order status / delivery delay / items → reads `commerce_demo.db` for the attached (and ownership-verified) order.
  - Cancellation → enforces eligibility (`Order Placed` / `Preparing`) and requires explicit `confirmed=true`.
  - Missing item / wrong item / product quality → multi-turn item selection and ticket creation.
  - Policy questions → tries RAGPipeline (after a fast 0.25s TCP probe to ChromaDB on `chroma_host:chroma_port`); falls back immediately to DB-backed `search_policies()` with citations.
  - Explicit human escalation → creates a real support ticket linked to the conversation and order.
- **`conversation_memory.py`** — Bounded recent-turn context retrieval scoped strictly by `user_id` and `conversation_id`.
- **`ticket_service.py`**, **`document_service.py`**, **`evaluation_service.py`**, **`feedback_service.py`**, **`chat_service.py`**.

### Preventing Chat Deadlocks
- `settings.chroma_port` defaults to **`8001`** (`backend/app/core/config.py`) so it never collides with Uvicorn on **`8000`**.
- `_is_chroma_reachable()` in `routes_chat.py` performs a `0.25s` TCP check before contacting ChromaDB.
- `POST /chat/message` is defined as a sync `def` endpoint so FastAPI runs it in a worker threadpool and never blocks the async event loop.

---

## 4. Auto-Synced Policy Knowledge Base

Files in [backend/policies](file:///e:/AssistIQ_AI-powered-E-commerce-Customer-Support/backend/policies):
1. `Account_and_Privacy_Policy.md`
2. `Order_Management_Policy.md`
3. `Payments_and_Promotions_Policy.md`
4. `Product_Warranty_Policy.md`
5. `Returns_and_Refunds_Policy.md`
6. `Rules_and_Regulations.md`
7. `Shipping_and_Delivery_Policy.md`
8. `Support_Escalation_and_Agent_Guidelines.md`
*(Skipping `README.md`.)*

### What happens when you change a policy file
1. Edit/add/delete any `.md` file in `backend/policies/`.
2. Within **~2 seconds** (or immediately on the next policy query in chat), `policy_sync.py` detects the file snapshot change and verifies the SHA-256 hash.
3. For **edited** files: `documents.version` increments (e.g., `1.0` → `1.1`) and `document_chunks` are replaced in a single transaction.
4. For **deleted** files: `documents.status` becomes `"inactive"` and `is_active` becomes `False`.
5. The BM25 index rebuilds from active DB chunks so the chatbot answers using the updated content right away.

---

## 5. Frontend Walkthrough (`frontend/src/`)

Configured in `frontend/src/App.tsx` with `ProtectedRoute` enforcing login and role checks (`customer`, `agent`, `admin`):

| Route | Component | Roles | Purpose |
|---|---|---|---|
| `/` | `features/customer-chat/Home.tsx` | Public | Landing page |
| `/login` | `features/auth/Login.tsx` | Public | Sign-in form |
| `/register` | `features/auth/Register.tsx` | Public | Account registration |
| `/forgot-password` | `features/auth/ForgotPassword.tsx` | Public | Password reset UI |
| `/dashboard` | `features/customer/Dashboard.tsx` | Any authenticated | Customer summary, active orders, refunds, open tickets |
| `/orders` | `features/customer/Orders.tsx` | Any authenticated | Order list, status filters, expandable order details, help link |
| `/account` | `features/customer/Account.tsx` | Any authenticated | Customer profile, contact & address info |
| `/chat` | `features/customer-chat/Chat.tsx` | Any authenticated | Order-aware support chat with quick replies & citations |
| `/conversations` | `features/conversations/Index.tsx` | All roles | Conversation history list |
| `/tickets` | `features/tickets/Index.tsx` | All roles | Ticket list, statuses, replies |
| `/agent/queue` | `features/agent/Queue.tsx` | `agent`, `admin` | Agent escalation queue with order context & internal notes |
| `/admin/overview` | `features/admin/Dashboard.tsx` | `admin` | Admin metrics & overview |
| `/admin/evaluation` | `features/admin/Evaluation.tsx` | `admin` | RAG evaluation runner & results |

API client helpers live in `frontend/src/lib/` (`api.ts`, `auth.ts`, `commerce.ts`, `admin.ts`).

---

## 6. Key User Journeys

1. **Order-Aware Delivery Help:** Customer clicks *"Get Help with BLK-ORD-90103"* on `/orders` → opens `/chat?order=BLK-ORD-90103` → asks *"Why is my order delayed?"* → backend reads `DeliveryInfo` from `commerce_demo.db` and returns partner, store, ETA, status note, and quick-action buttons.
2. **Policy Question:** Customer asks *"What is your refund and return policy?"* → orchestrator checks ChromaDB (`:8001`, 0.25s timeout) and falls back to DB-backed BM25 over `backend/policies/` → returns grounded answer with source citations.
3. **Confirmed Cancellation:** Eligible orders (`Order Placed` / `Preparing`) require `confirmed=true`. Delivered orders are rejected (`400`). On success, order status becomes `Cancelled` and a simulated refund record is created in `commerce_demo.db`.
4. **Human Escalation:** Customer requests a human agent → `TicketService` creates a real ticket in `supportrag.db` linked to `conversation_id` and `order_code`, visible in `/tickets` and `/agent/queue`.

---

## 7. Security & Isolation

- **Authentication:** JWT bearer tokens verified on all protected endpoints (`401` when unauthenticated).
- **RBAC:** Backend enforces `customer`, `agent`, and `admin` permissions on every route.
- **Cross-Customer Isolation:** Customers can only view/attach their own orders (`403` otherwise), conversations (`404` otherwise), and tickets (`403`/`404` otherwise).
- **Internal Notes Privacy:** Agent internal comments are hidden from customers.

---

## 8. Running & Testing Locally

```bash
# 1. Backend setup & seed (from backend/)
cd backend
python scripts/seed_demo_users.py
python scripts/seed_demo_customers.py
python scripts/verify_demo_db.py

# 2. Start backend
uvicorn app.main:app --host 127.0.0.1 --port 8000

# 3. Run backend tests (from backend/)
pytest tests -v

# 4. Start frontend (from frontend/)
cd ../frontend
npm install
npm run dev -- --host 127.0.0.1 --port 5173

# 5. Production build check (from frontend/)
npm run build
```

For demo customer usernames, passwords, and pre-seeded orders, see [Docs/DEMO_CREDENTIALS.md](DEMO_CREDENTIALS.md).
