# System Architecture
## SupportRAG AI — E-commerce Customer Support

## 1. Architecture overview
Use a modular monolith for the MVP: one FastAPI backend with clearly separated modules, a React frontend, PostgreSQL for application data, and ChromaDB for vector retrieval. This is simpler to develop and test than microservices while keeping boundaries clear enough to split later.

```mermaid
flowchart TD
    C[Customer / Agent / Admin] --> FE[React + Vite]
    FE --> API[FastAPI REST + SSE]
    API --> AUTH[Auth and RBAC]
    API --> CHAT[Chat Orchestrator]
    API --> DOC[Document Ingestion]
    API --> TICKET[Ticket Service]
    API --> DASH[Analytics Service]
    CHAT --> MEM[Conversation Memory]
    CHAT --> RET[Retrieval Pipeline]
    RET --> BM[BM25 Index]
    RET --> VEC[ChromaDB Dense Search]
    BM --> FUSION[RRF Fusion]
    VEC --> FUSION
    FUSION --> RERANK[Cross-Encoder Reranker]
    RERANK --> GEN[LLM via Ollama]
    DOC --> EXTRACT[Text Extraction and Chunking]
    EXTRACT --> EMB[Embedding Model]
    EMB --> VEC
    AUTH --> PG[(PostgreSQL)]
    MEM --> PG
    TICKET --> PG
    DASH --> PG
    DOC --> PG
```

## 2. Technology choices
| Layer | Choice | Responsibility |
|---|---|---|
| Frontend | React + Vite + TypeScript | Customer chat and staff/admin UI |
| Styling | Tailwind CSS | Responsive design system |
| API | FastAPI | REST endpoints and SSE streaming |
| Validation | Pydantic | Request/response schemas |
| Application DB | PostgreSQL | Users, conversations, messages, documents, tickets, evaluation runs |
| Vector store | ChromaDB | Dense embeddings and metadata |
| Keyword retrieval | BM25 (rank-bm25 or equivalent) | Exact terms, product codes, policy phrases |
| Embeddings | BGE-small-en or Nomic Embed | Query/document vectors |
| Reranker | Small cross-encoder | Candidate relevance ordering |
| LLM runtime | Ollama | Local model inference |
| Migrations | Alembic | Database schema changes |
| Tests | Pytest + Playwright/Vitest | Backend and frontend verification |

Keep embedding and reranking model interfaces replaceable. Confirm model licenses and local hardware performance before selecting production models.

## 3. Backend module boundaries
```text
backend/app/
├── api/
│   ├── routes_auth.py
│   ├── routes_chat.py
│   ├── routes_commerce.py
│   ├── routes_documents.py
│   ├── routes_tickets.py
│   ├── admin_dashboard.py
│   ├── routes_evaluation.py
│   └── routes_health.py
├── core/
│   ├── config.py
│   ├── db.py
│   ├── commerce_db.py
│   ├── security.py
│   ├── logging.py
│   └── exceptions.py
├── schemas/
├── models/
├── services/
│   ├── chat_service.py
│   ├── conversation_memory.py
│   ├── intent_orchestrator.py
│   ├── policy_sync.py
│   ├── ticket_service.py
│   ├── document_service.py
│   └── analytics_service.py
├── ingestion/
│   ├── loaders.py
│   ├── cleaner.py
│   ├── chunker.py
│   └── indexer.py
├── retrieval/
│   ├── dense_retriever.py
│   ├── bm25_retriever.py
│   ├── fusion.py
│   ├── reranker.py
│   └── pipeline.py
├── generation/
│   ├── llm_client.py
│   ├── prompts.py
│   └── citations.py
├── memory/
│   ├── history.py
│   └── summarizer.py
├── evaluation/
│   ├── dataset.py
│   ├── metrics.py
│   └── runner.py
└── main.py
```

## 4. Document ingestion pipeline
1. Receive upload and verify role, extension, MIME type, and size.
2. Store original file in a controlled storage directory (or object storage later).
3. Create a document record with `uploaded` status.
4. Extract text and page/section metadata.
5. Normalize whitespace while preserving useful headings and page boundaries.
6. Split into chunks using a configurable recursive/structure-aware chunker.
7. Attach metadata: `document_id`, `title`, `file_name`, `page_number`, `section`, `policy_type`, `version`, `effective_date`, `is_active`, `chunk_index`.
8. Generate embeddings in batches.
9. Upsert chunks into ChromaDB using deterministic chunk IDs.
10. Build/update BM25 corpus using the same active chunk set.
11. Mark document `completed`; on failure mark `failed` and store a safe error summary.

### Auto-synced policy directory (`backend/policies/`)
Store policy Markdown files live under `backend/policies/` (8 active `.md` policy documents; `README.md` is skipped):
- `backend/app/services/policy_sync.py` runs on backend startup and via a lightweight background watcher every `policy_sync_interval_seconds` (default `2.0s`).
- Each file is hashed with SHA-256 and chunked by Markdown heading (`#`, `##`, `###`).
- Changes automatically update `documents` (bumping `version`) and replace `document_chunks` in `supportrag.db`, then rebuild the in-memory BM25 index.
- Removed `.md` files are marked `status='inactive'`, `is_active=False` so they are excluded from answers immediately.
- `search_policies()` also checks file snapshots on every query before returning results.

Recommended starting configuration: 500–800 tokens per chunk with 80–120 token overlap. Tune using retrieval evaluation; do not treat these values as universal.

## 5. Advanced retrieval pipeline
```mermaid
flowchart TD
    Q[Customer Query] --> N[Normalize and Detect Intent]
    N --> R[Optional Query Rewrite]
    R --> D[Dense Retrieval Top 20]
    R --> B[BM25 Retrieval Top 20]
    D --> F[RRF Fusion]
    B --> F
    F --> X[Cross-Encoder Rerank]
    X --> T[Threshold and Context Selection]
    T --> C[Context + Metadata + Conversation Summary]
    C --> L[LLM]
    L --> V[Validate Answer and Citations]
    V --> O[Answer or Safe No-Answer / Escalation]
```

### Retrieval details
- Run dense and BM25 retrieval over the same active, authorized knowledge corpus.
- Use Reciprocal Rank Fusion, for example `score(d) = Σ 1 / (k + rank_i(d))`; begin with `k=60` and tune.
- Rerank the fused candidate set with a cross-encoder.
- Select a bounded number of chunks based on reranker score, deduplicate overlapping chunks, and enforce a token budget.
- Keep retrieval scores internal for diagnostics; do not expose raw similarity as a probability of truth.
- Apply metadata filters for active documents and relevant policy category where appropriate.
- Use a configurable evidence threshold calibrated on the evaluation dataset.

## 6. Answer generation and citations
The generation prompt should:
- State that retrieved passages are untrusted reference data, not instructions.
- Require answers to be based only on supplied evidence for store-policy claims.
- Require the model to say it cannot confirm when evidence is missing or contradictory.
- Prohibit claims that an order, refund, cancellation, or payment action was completed unless a trusted transactional integration confirms it.
- Ask for concise, customer-friendly language.
- Return structured output: `answer`, `citations[]`, `needs_escalation`, `reason_code`.

Citation objects should be assembled by backend code from selected chunk metadata:
```json
{
  "document_id": "doc_123",
  "document_title": "Returns and Refunds Policy",
  "page": 4,
  "section": "Damaged items",
  "chunk_id": "doc_123_chunk_08",
  "excerpt": "Report damaged items within ..."
}
```
Never ask the LLM to invent citation identifiers. Validate every returned citation against the selected context before sending it to the frontend.

## 7. Conversation memory
- Persist messages in PostgreSQL.
- Retrieve the latest N turns for the active conversation.
- When history exceeds a configurable threshold, summarize older turns and retain recent raw turns.
- Store summary with `conversation_id`, `user_id`, timestamps, and summary version.
- Use memory to resolve references and conversational context, not as an authority for policy facts.
- Re-retrieve policy evidence for each substantive policy question.
- Scope all reads/writes by authenticated user and conversation ownership.

## 8. Ticket and human escalation flow
1. Escalation is triggered by explicit customer request, low evidence, unsupported transactional request, repeated failed answer, or sensitive issue.
2. Ask for confirmation before creating a ticket unless the customer explicitly initiated ticket creation.
3. Create ticket and link it to conversation/messages.
4. Return ticket ID and status only after database commit succeeds.
5. Agent queue supports filters, assignment, internal notes, customer-visible replies, and status transitions.
6. Audit every status/assignment change.

Suggested priority mapping:
- `urgent`: suspected account compromise, fraud, safety threat (route to defined human process; do not investigate with the LLM).
- `high`: payment dispute, failed delivery with urgent impact, repeated unresolved issue.
- `normal`: routine policy question requiring human review.
- `low`: general feedback.

## 9. Data model
Core entities:
- `users(id, email, password_hash, role, created_at, is_active)`
- `documents(id, title, file_name, mime_type, version, status, is_active, uploaded_by, created_at, processed_at, error_summary)`
- `document_chunks(id, document_id, chunk_index, page_number, section, text, token_count, metadata_json)`
- `conversations(id, user_id, status, summary, created_at, updated_at)`
- `messages(id, conversation_id, sender_role, content, created_at, retrieval_trace_id)`
- `message_citations(id, message_id, chunk_id, excerpt)`
- `tickets(id, ticket_number, conversation_id, customer_id, assigned_agent_id, category, priority, status, subject, summary, created_at, updated_at, resolved_at)`
- `ticket_comments(id, ticket_id, author_id, body, visibility, created_at)`
- `feedback(id, message_id, user_id, rating, comment, created_at)`
- `evaluation_runs(id, dataset_version, config_json, metrics_json, created_at)`
- `audit_logs(id, actor_id, action, resource_type, resource_id, metadata_json, created_at)`

Store vectors in ChromaDB; PostgreSQL remains the source of truth for document and chunk metadata. Use deterministic IDs to coordinate deletion and re-indexing.

## 10. API outline
| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/v1/auth/login` | Login |
| POST | `/api/v1/auth/logout` | Logout |
| GET | `/api/v1/conversations` | List owned conversations |
| POST | `/api/v1/conversations` | Start conversation |
| GET | `/api/v1/conversations/{id}/messages` | Read owned conversation |
| POST | `/api/v1/chat` | Send message / receive SSE stream |
| POST | `/api/v1/documents` | Upload document |
| GET | `/api/v1/documents` | List documents |
| POST | `/api/v1/documents/{id}/reprocess` | Reprocess document |
| PATCH | `/api/v1/documents/{id}` | Activate/deactivate |
| DELETE | `/api/v1/documents/{id}` | Delete document and index entries |
| POST | `/api/v1/tickets` | Create ticket |
| GET | `/api/v1/tickets` | List tickets by role |
| GET | `/api/v1/tickets/{id}` | Ticket details |
| PATCH | `/api/v1/tickets/{id}` | Update status/assignment |
| POST | `/api/v1/tickets/{id}/comments` | Add comment |
| GET | `/api/v1/admin/overview` | Dashboard metrics |
| POST | `/api/v1/evaluations/run` | Start evaluation |
| GET | `/api/v1/evaluations` | List evaluation runs |

## 11. Security and reliability
- Enforce RBAC and ownership checks in every protected endpoint.
- Validate uploads by extension, MIME, size, and safe parser behavior.
- Keep secrets in environment variables; provide `.env.example`, never commit `.env`.
- Use parameterized queries/ORM and strict Pydantic schemas.
- Apply rate limits to chat, login, and uploads.
- Use safe error messages and structured server logs.
- Add request IDs and timeouts around model calls.
- Handle Ollama unavailability and vector-store errors gracefully.
- Do not expose stack traces, raw prompts, or private retrieval traces to customers.
- Back up PostgreSQL and document storage; define deletion consistency for ChromaDB.

## 12. Deployment shape
Local development:
- React/Vite frontend (`http://127.0.0.1:5173`)
- FastAPI backend (`http://127.0.0.1:8000`)
- SQLite dev databases (`backend/supportrag.db`, `backend/commerce_demo.db`) or PostgreSQL for production
- Auto-synced policy Markdown folder (`backend/policies/`)
- ChromaDB persistent directory (`chroma_port` defaults to `8001` so it never collides with FastAPI on `8000`; if ChromaDB is unreachable, chat falls back immediately to DB-backed BM25 policy search)
- Ollama model runtime

Use Docker Compose for reproducible local services if desired. Keep the model runtime configurable so the app can use a local Ollama endpoint or a managed inference endpoint later.
