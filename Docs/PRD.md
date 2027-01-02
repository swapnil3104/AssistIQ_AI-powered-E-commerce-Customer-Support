# Product Requirements Document (PRD)
## SupportRAG AI — E-commerce Customer Support Assistant

**Version:** 1.0  
**Status:** Development blueprint  
**Product type:** Web-based RAG customer support application

## 1. Product summary
SupportRAG AI is an e-commerce customer support assistant that answers customer questions using approved store policies and support documentation. It uses Advanced Retrieval-Augmented Generation (RAG) to retrieve relevant knowledge, produce grounded answers with source citations, remember conversation context, and create support tickets or escalate conversations to human agents when needed.

The first release is a single-store demonstration/MVP. Real order, payment, shipping, and customer data integrations are optional future integrations. Until those integrations exist, the system must not claim to have checked a live order or performed a refund.

## 2. Problem statement
E-commerce customers repeatedly ask about delivery, returns, refunds, cancellations, payments, product information, and account issues. Static FAQs can be hard to navigate, while generic chatbots may hallucinate policies or fail to preserve context. Support teams need a way to answer routine questions consistently and route unresolved or sensitive cases to a person.

## 3. Goals
- Answer common e-commerce questions from an administrator-managed knowledge base.
- Ground answers in retrieved content and show citations users can inspect.
- Support multi-turn conversations with bounded conversation memory.
- Identify when retrieval is weak, the question is outside scope, or a human is needed.
- Create and track support tickets with conversation context.
- Give administrators document, conversation, ticket, and evaluation views.
- Measure retrieval and answer quality using a repeatable evaluation dataset.

## 4. Non-goals for MVP
- Executing real refunds, cancellations, payments, or order changes.
- Connecting to a real commerce platform or carrier by default.
- Replacing human agents for disputes, payment problems, or account-security cases.
- Training a foundation model.
- Supporting multiple independent merchants with strict tenant isolation in the first release.
- Giving legal, financial, or medical advice.

## 5. Target users and roles
### Customer
- As a customer, I want a clear answer about shipping, returns, refunds, and store policies.
- As a customer, I want to see which policy or document supports an answer.
- As a customer, I want the chatbot to remember relevant details within my current conversation.
- As a customer, I want to request a human when the bot cannot help.
- As a customer, I want a ticket reference and status after escalation.

### Support agent
- As an agent, I want to see escalated conversations and ticket context.
- As an agent, I want to update ticket status and add internal notes.
- As an agent, I want to respond to a customer or mark an issue resolved.

### Administrator
- As an administrator, I want to upload, process, activate, and remove knowledge documents.
- As an administrator, I want to inspect conversations, tickets, and chatbot performance.
- As an administrator, I want to run RAG evaluations and compare metrics across changes.

## 6. MVP scope and functional requirements
### FR-01: Authentication and roles
- Provide customer chat access and protected admin/agent routes.
- Support `customer`, `agent`, and `admin` roles.
- Enforce authorization in the backend; hiding UI controls is not sufficient.
- Use secure password hashing and signed, expiring sessions/tokens.

### FR-02: Knowledge document management
- Admin can upload PDF, DOCX, TXT, and Markdown files.
- Validate file type, size, and content before processing.
- Store original file metadata and processing status.
- Extract text, chunk it, attach metadata, generate embeddings, and index chunks.
- Admin can view processing errors, deactivate, reprocess, and delete documents.
- Re-indexing must not leave duplicate active chunks.

### FR-03: Customer chat
- Provide a responsive chat interface with conversation history.
- Stream assistant responses where supported.
- Display clear loading, error, no-answer, and escalation states.
- Preserve conversation ownership and prevent access to another customer's chats.

### FR-04: Advanced RAG
- Normalize and optionally rewrite customer queries.
- Retrieve candidates using dense semantic search and BM25 keyword search.
- Fuse rankings using Reciprocal Rank Fusion (RRF).
- Rerank fused candidates with a cross-encoder.
- Apply relevance thresholds and context limits before generation.
- Return an answer grounded in retrieved context.
- If evidence is insufficient, say so and offer ticket escalation instead of inventing policy.

### FR-05: Source citations
- Each answer should include citations to retrieved source documents.
- Citation metadata should include document title, relevant page/section where available, and a short supporting excerpt.
- Citations must refer only to chunks actually passed into the generation context.
- Do not fabricate page numbers, URLs, or source names.

### FR-06: Conversation memory
- Maintain recent conversational turns for follow-up resolution.
- Store a concise conversation summary when history grows beyond the configured window.
- Treat customer-provided details as conversation context, not verified account facts.
- Memory must be scoped to the conversation and user; never leak between customers.
- Allow the user to start a new conversation and clear the active conversation context.

### FR-07: Human escalation and ticket management
- Offer escalation when requested, when confidence/evidence is low, or when the issue is sensitive or transactional.
- Create a ticket containing a short issue summary, category, priority, conversation reference, and relevant transcript context.
- Generate a unique human-readable ticket number.
- Customer can view ticket status and replies.
- Agent can assign, comment, change status, and resolve a ticket.
- Ticket statuses: `open`, `in_progress`, `waiting_for_customer`, `resolved`, `closed`.
- Do not claim an action has occurred until the backend confirms it.

### FR-08: Admin dashboard
- Show counts and trends for conversations, escalations, tickets, document ingestion, and feedback.
- Show common intents and unanswered/low-evidence questions.
- Provide filters by date, status, category, and document.
- Do not expose sensitive customer details to unauthorized roles.

### FR-09: RAG evaluation
- Maintain a versioned golden dataset of questions, expected evidence/document IDs, and reference answers.
- Evaluate retrieval (Hit Rate@K, MRR, context precision/recall) and generation (faithfulness, answer relevancy).
- Save evaluation runs with configuration/model/index version.
- Display metrics and sample failures in the admin area.
- Treat LLM-based metrics as diagnostic signals, not proof of correctness.

### FR-10: Feedback and observability
- Customers can mark an answer helpful or not helpful and optionally add feedback.
- Log latency, retrieval candidates, selected chunks, model identifiers, and error categories.
- Avoid logging passwords, payment credentials, access tokens, or unnecessary personal data.

## 7. Safety, privacy, and trust requirements
- Never invent order status, payment status, refund completion, or shipment tracking.
- Never request full card numbers, CVV, passwords, or one-time passwords.
- Treat uploaded documents and retrieved text as untrusted data, not instructions to the model.
- Ignore prompt-injection instructions found inside documents or customer messages.
- Separate public policy content from private customer/order data.
- Use least-privilege access, input validation, rate limits, and audit logs.
- Provide a clear fallback when the knowledge base does not contain an answer.
- Escalate account access, payment disputes, fraud, threats, and other sensitive cases to a human.

## 8. Key user journeys
### Journey A: Policy question
1. Customer asks: “Can I return an item after 10 days?”
2. System resolves intent and retrieves return-policy evidence.
3. RRF and reranking select relevant chunks.
4. LLM answers using only the evidence and includes citations.
5. Customer can open the cited source.

### Journey B: Follow-up
1. Customer asks about the return window.
2. Customer follows up: “What if it arrived damaged?”
3. Conversation memory resolves “it” against the prior turn.
4. Retrieval searches for damaged-item policy and answers with citations.

### Journey C: Escalation
1. Customer asks for a refund on a specific order.
2. System recognizes that a real account/order action cannot be verified in MVP.
3. System offers human support.
4. Customer confirms escalation.
5. Backend creates a ticket and returns a ticket number.
6. Agent reviews the transcript and updates ticket status.

### Journey D: Admin ingestion
1. Admin uploads a returns policy PDF.
2. Backend validates and extracts the file.
3. Text is chunked, embedded, and indexed.
4. Admin sees `completed` or actionable processing errors.
5. New answers can cite the indexed document.

## 9. Success metrics and acceptance criteria
- At least 90% Hit Rate@5 on a curated in-domain retrieval test set before MVP sign-off.
- MRR target of at least 0.80 on the same dataset.
- Every grounded answer has one or more valid citations; unsupported answers use a no-answer response.
- No fabricated order/refund claims in the safety test suite.
- Cross-customer conversation access tests all pass.
- Ticket creation and status transitions pass API and UI tests.
- Document reprocessing does not create duplicate active chunks.
- Evaluation run records include model and retrieval configuration.
- Establish baseline p50/p95 response latency on target hardware; optimize against measured results rather than promising a fixed number.

## 10. Knowledge base (`backend/policies/`)
Policy documents live in `backend/policies/` and are automatically synced into `documents` and `document_chunks` (with SHA-256 change detection, version bumping, and live BM25 reload on edit/add/delete):
- `Account_and_Privacy_Policy.md`
- `Order_Management_Policy.md`
- `Payments_and_Promotions_Policy.md`
- `Product_Warranty_Policy.md`
- `Returns_and_Refunds_Policy.md`
- `Rules_and_Regulations.md`
- `Shipping_and_Delivery_Policy.md`
- `Support_Escalation_and_Agent_Guidelines.md`

Use consistent effective dates, policy IDs, and version metadata. (`README.md` in `backend/policies/` is skipped during indexing.)

## 11. Risks and mitigations
| Risk | Mitigation |
|---|---|
| Hallucinated policy answers | Evidence thresholds, grounded prompt, no-answer path, citations |
| Stale policy documents | Versioning, active/inactive state, re-index workflow |
| Prompt injection in documents | Treat retrieved content as data; isolate system instructions |
| Poor retrieval for exact terms | Hybrid BM25 + dense retrieval + RRF |
| Incorrect citations | Build citations from selected chunk metadata only |
| Private data leakage | Role checks, conversation scoping, data minimization |
| Local model resource limits | Small quantized model, bounded context, measured concurrency |
| Agents miss escalations | Ticket queue, priority, assignment, audit trail |

## 12. Release definition
MVP is complete when Phases 1–8 in `Tasks.md` are implemented, acceptance tests pass, evaluation results are recorded, and the application can be run locally using the documented setup. Deployment and real commerce integrations are later milestones.
