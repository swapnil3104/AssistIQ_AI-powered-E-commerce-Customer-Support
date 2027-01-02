# AssistIQ Demo Customers & Login Credentials

> **Local Testing Only** — Do NOT use these demo credentials in production.

## Separate Database Overview

- **Auth & Support DB:** `backend/supportrag.db` (users, conversations, messages, tickets, documents, document_chunks, audit logs, evaluation runs)
- **Commerce Demo DB:** `backend/commerce_demo.db` (20 customer profiles, 24 products, 42 orders, 108 order items, 42 payments, 7 refunds, 42 delivery records)
- **Policy Knowledge Base:** `backend/policies/` (8 policy `.md` files automatically synced into `documents` & `document_chunks` on startup and whenever edited/added/deleted; `README.md` is skipped)
- **Seed script:** `backend/scripts/seed_demo_customers.py` (idempotent)
- **Verify script:** `backend/scripts/verify_demo_db.py`

> **Note:** ChromaDB defaults to `localhost:8001` (separate from FastAPI on `8000`). If ChromaDB/Ollama is offline, policy questions fall back immediately to the auto-synced DB-backed BM25 index over `backend/policies/`.

> All 20 customer accounts below have `role="customer"` and work directly with `POST /auth/login` (using `username` and `password`).
> Existing `admin`, `agent`, and `customer` accounts in `supportrag.db` are preserved (total: **23 users**).

## 20 Demo Customer Login Credentials

| # | Customer ID | Name | Username | Email | Password | City | Seeded Orders (ID & Status) |
|---|---|---|---|---|---|---|---|
| 1 | `BLK-CUST-10245` | Rahul Sharma | `rahul.sharma` | `rahul.sharma@example.com` | `BlinkitDemo@101` | Pune | `BLK-ORD-90101` (Delivered — includes Amul Milk 1L), `BLK-ORD-90102` (Out for Delivery, delayed), `BLK-ORD-90103` (Preparing), `BLK-ORD-90104` (Refund Processing) |
| 2 | `BLK-CUST-10246` | Priya Patel | `priya.patel` | `priya.patel@example.com` | `BlinkitDemo@102` | Ahmedabad | `BLK-ORD-90105` (Preparing), `BLK-ORD-90106` (Delivered) |
| 3 | `BLK-CUST-10247` | Arjun Mehta | `arjun.mehta` | `arjun.mehta@example.com` | `BlinkitDemo@103` | Gurugram | `BLK-ORD-90107` (Out for Delivery), `BLK-ORD-90108` (Delivered) |
| 4 | `BLK-CUST-10248` | Sneha Iyer | `sneha.iyer` | `sneha.iyer@example.com` | `BlinkitDemo@104` | Bengaluru | `BLK-ORD-90109` (Delivered), `BLK-ORD-90110` (Preparing) |
| 5 | `BLK-CUST-10249` | Vikram Singh | `vikram.singh` | `vikram.singh@example.com` | `BlinkitDemo@105` | Noida | `BLK-ORD-90111` (Cancelled), `BLK-ORD-90112` (Delivered) |
| 6 | `BLK-CUST-10250` | Ananya Verma | `ananya.verma` | `ananya.verma@example.com` | `BlinkitDemo@106` | Jaipur | `BLK-ORD-90113` (Refund Processing), `BLK-ORD-90114` (Delivered) |
| 7 | `BLK-CUST-10251` | Rohan Kulkarni | `rohan.kulkarni` | `rohan.kulkarni@example.com` | `BlinkitDemo@107` | Mumbai | `BLK-ORD-90115` (Order Placed), `BLK-ORD-90116` (Delivered) |
| 8 | `BLK-CUST-10252` | Kavya Nair | `kavya.nair` | `kavya.nair@example.com` | `BlinkitDemo@108` | Kochi | `BLK-ORD-90117` (Preparing), `BLK-ORD-90118` (Delivered) |
| 9 | `BLK-CUST-10253` | Aditya Reddy | `aditya.reddy` | `aditya.reddy@example.com` | `BlinkitDemo@109` | Hyderabad | `BLK-ORD-90119` (Out for Delivery), `BLK-ORD-90120` (Delivered) |
| 10 | `BLK-CUST-10254` | Meera Joshi | `meera.joshi` | `meera.joshi@example.com` | `BlinkitDemo@110` | Pune | `BLK-ORD-90121` (Delivered), `BLK-ORD-90122` (Preparing) |
| 11 | `BLK-CUST-10255` | Karan Malhotra | `karan.malhotra` | `karan.malhotra@example.com` | `BlinkitDemo@111` | New Delhi | `BLK-ORD-90123` (Cancelled), `BLK-ORD-90124` (Delivered) |
| 12 | `BLK-CUST-10256` | Divya Menon | `divya.menon` | `divya.menon@example.com` | `BlinkitDemo@112` | Chennai | `BLK-ORD-90125` (Refund Processing), `BLK-ORD-90126` (Delivered) |
| 13 | `BLK-CUST-10257` | Siddharth Das | `siddharth.das` | `siddharth.das@example.com` | `BlinkitDemo@113` | Kolkata | `BLK-ORD-90127` (Order Placed), `BLK-ORD-90128` (Delivered) |
| 14 | `BLK-CUST-10258` | Pooja Gupta | `pooja.gupta` | `pooja.gupta@example.com` | `BlinkitDemo@114` | Lucknow | `BLK-ORD-90129` (Preparing), `BLK-ORD-90130` (Delivered) |
| 15 | `BLK-CUST-10259` | Nikhil Bansal | `nikhil.bansal` | `nikhil.bansal@example.com` | `BlinkitDemo@115` | Chandigarh | `BLK-ORD-90131` (Out for Delivery), `BLK-ORD-90132` (Delivered) |
| 16 | `BLK-CUST-10260` | Ritika Kapoor | `ritika.kapoor` | `ritika.kapoor@example.com` | `BlinkitDemo@116` | Indore | `BLK-ORD-90133` (Delivered), `BLK-ORD-90134` (Preparing) |
| 17 | `BLK-CUST-10261` | Manish Tiwari | `manish.tiwari` | `manish.tiwari@example.com` | `BlinkitDemo@117` | Bhopal | `BLK-ORD-90135` (Cancelled), `BLK-ORD-90136` (Delivered) |
| 18 | `BLK-CUST-10262` | Ishita Desai | `ishita.desai` | `ishita.desai@example.com` | `BlinkitDemo@118` | Surat | `BLK-ORD-90137` (Refund Processing), `BLK-ORD-90138` (Delivered) |
| 19 | `BLK-CUST-10263` | Harsh Vardhan | `harsh.vardhan` | `harsh.vardhan@example.com` | `BlinkitDemo@119` | Bengaluru | `BLK-ORD-90139` (Order Placed), `BLK-ORD-90140` (Delivered) |
| 20 | `BLK-CUST-10264` | Tanvi Choudhary | `tanvi.choudhary` | `tanvi.choudhary@example.com` | `BlinkitDemo@120` | Jaipur | `BLK-ORD-90141` (Preparing), `BLK-ORD-90142` (Delivered) |

## Quick Test Scenarios (by Account)

- **Missing / Wrong Item (Delivered):** Login as `rahul.sharma` → select `BLK-ORD-90101` (contains `Amul Taaza Toned Milk 1 L`).
- **Delayed Delivery:** Login as `rahul.sharma` → select `BLK-ORD-90102` (`Out for Delivery`, marked delayed).
- **Order Cancellation (Eligible):** Login as `rahul.sharma` → select `BLK-ORD-90103` (`Preparing`), or `rohan.kulkarni` → `BLK-ORD-90115` (`Order Placed`).
- **Refund Status Tracking:** Login as `rahul.sharma` → select `BLK-ORD-90104` (`Refund Processing`), or `ananya.verma` → `BLK-ORD-90113`.
- **Already Cancelled Order:** Login as `vikram.singh` → `BLK-ORD-90111` (`Cancelled`, prepaid refund initiated).
