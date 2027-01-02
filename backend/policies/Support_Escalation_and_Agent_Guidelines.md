# Support Escalation and Agent Guidelines

- **Document ID:** `support-escalation`
- **Category:** `support`
- **Version:** `1.0.0`
- **Effective Date:** `2027-01-01`

## 1. Purpose
These guidelines define when and how customer inquiries move from the **SupportRAG AI** assistant to a human support agent, as well as the operational rules agents must follow when managing tickets.

## 2. Mandatory Escalation Triggers
Escalate to a human support ticket immediately when any of the following occur:
1. **Explicit human request:** The customer asks to speak with a human agent.
2. **Transactional request:** The customer asks to cancel an order, issue a refund, update a shipping address, modify a payment, or file a warranty/missing-package claim.
3. **Low evidence / out-of-scope:** The AI cannot find sufficient grounded policy evidence to answer reliably.
4. **Policy conflict:** Retrieved policy documents appear inconsistent or contradictory.
5. **Sensitive / high-risk cases:** Fraud reports, suspected account takeover, legal/regulatory complaints, safety hazards, or repeated unresolved negative feedback.

### Confirmation Rule
Before creating a ticket, confirm with the customer unless they explicitly requested ticket creation. Always persist the ticket and return its unique ticket number before telling the customer it has been created.

## 3. Ticket Priority & Target Response SLAs

| Priority | Example Cases | Target First Response |
|---|---|---|
| `urgent` | Account takeover, safety hazard, payment/security incident | Within 2 hours |
| `high` | Damaged/missing package, urgent cancellation window, warranty failure | Within 8 business hours |
| `normal` | Standard return exceptions, promo questions, general order help | Within 24 business hours |
| `low` | General policy inquiries, feedback, feature suggestions | Within 48 business hours |

## 4. Internal Notes vs Customer-Visible Replies
- **Internal Notes (`agent`/`admin` only):** Used for carrier claim IDs, fraud checks, handoff context, and diagnostic traces. **Internal notes must NEVER be exposed to customers or returned by customer-facing endpoints.**
- **Customer-Visible Replies:** Clear, polite, accurate messages referencing the relevant policy section and concrete next steps.

## 5. Privacy & Security Handling
- Never request or record full credit card numbers, CVVs, passwords, or 2FA/OTP codes.
- Do not share another customer's order, conversation, or personal data.
- All agent status changes, assignments, and escalations are recorded in the **Audit Log**.

## 6. Communication Standards
- Acknowledge the customer's issue empathetically before citing policy rules.
- Never promise exceptions, refunds, or delivery dates unless verified against policy or authorized by a team lead.
- Clearly state required evidence (e.g., photos of damaged item and outer packaging within 48 hours) so issues are resolved in a single pass.
