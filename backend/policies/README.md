# Store Policies, Rules & Regulations Index
## SupportRAG AI (AssistIQ)

**Version:** `1.0.0`  
**Effective Date:** `2027-01-01`  
**Status:** Active (Aligned with RAG Evaluation Corpus `corpus_v1.json`)

This directory contains the authoritative customer-facing policies, order rules, warranty terms, privacy disclosures, and support regulations for **SupportRAG AI (AssistIQ)**. These Markdown documents are formatted with clear headings and sections so they can be uploaded directly into the SupportRAG knowledge ingestion pipeline.

## Document Directory

| Document ID | Title | File | Category |
|---|---|---|---|
| `returns-policy` | Returns and Refunds Policy | [Returns_and_Refunds_Policy.md](Returns_and_Refunds_Policy.md) | `returns` |
| `shipping-policy` | Shipping and Delivery Policy | [Shipping_and_Delivery_Policy.md](Shipping_and_Delivery_Policy.md) | `shipping` |
| `orders-policy` | Order Management Policy | [Order_Management_Policy.md](Order_Management_Policy.md) | `orders` |
| `warranty-policy` | Product Warranty Policy | [Product_Warranty_Policy.md](Product_Warranty_Policy.md) | `warranty` |
| `payments-policy` | Payments and Promotions Policy | [Payments_and_Promotions_Policy.md](Payments_and_Promotions_Policy.md) | `payments` |
| `privacy-policy` | Account and Privacy Policy | [Account_and_Privacy_Policy.md](Account_and_Privacy_Policy.md) | `privacy` |
| `rules-regulations` | Rules and Regulations (Terms of Use) | [Rules_and_Regulations.md](Rules_and_Regulations.md) | `legal` |
| `support-escalation` | Support Escalation and Agent Guidelines | [Support_Escalation_and_Agent_Guidelines.md](Support_Escalation_and_Agent_Guidelines.md) | `support` |

## Governance & Versioning
- **Consistency:** Core policy numbers, windows, fees, and exceptions in these documents match `backend/app/evaluation/datasets/corpus_v1.json` and `backend/app/evaluation/datasets/golden_v1.json`.
- **Change Control:** Whenever a policy changes, update the version and effective date at the top of the document, re-ingest it into the knowledge base, and re-run the Phase 8 RAG evaluation (`python -m app.evaluation.cli --dataset golden_v1 --compare`).
- **Source of Truth:** AI answers must always cite retrieved chunks from active policy documents and never rely on prior model knowledge or fabricate terms.
