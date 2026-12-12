# Local Shop Ordering App — System, Database & Workflow Plan

## Context
A marketplace where **Owners** run local shops, **Consumers** order from them (including free-text *custom items* the shop doesn't list), and **Admins** moderate. The core difference from a normal e-commerce app: an order is **negotiated** — the consumer requests, both sides comment, the owner prices custom items and submits a **final order**, and the consumer **agrees** before fulfilment (pickup or home delivery, handled by the owner). The design below is built around that negotiation loop.

**Assumptions (change if needed):** web-first responsive app (mobile app later on the same API), cash on delivery / pay at pickup (no online payment in v1), one order = one shop.

---

## 1. System Architecture

```
[Web app (Next.js/React)]   [Mobile app later (React Native)]
              \                   /
               REST/JSON API + WebSocket (chat & live status)
                        |
            [Backend: Node.js (NestJS) or Django]
             ├─ Auth module (JWT + OTP)
             ├─ Users / Addresses
             ├─ Shops / Items (owner)
             ├─ Search (location + text)
             ├─ Cart / Wishlist (consumer)
             ├─ Orders (state machine) / Delivery
             ├─ Messages (comments/queries)
             ├─ Notifications (in-app, SMS, email)
             └─ Admin
                        |
   PostgreSQL + PostGIS (data, geo search) | Redis (OTP, rate limits, sessions, queues)
   Object storage (S3/Cloudinary: item & shop images) | SMS gateway + SMTP (OTP & alerts)
   Maps/Geocoding API (address → lat/lng, map pin picker)
```

- **Auth:** register with mobile *or* email → OTP sent → verify → account active. Login with password, or OTP-only login. JWT access token + refresh token. Role stored on the user; route guards per role.
- **Validation:** OTP (6 digits, hashed, 5‑min expiry, max 5 attempts, resend cooldown 60 s, rate‑limited per phone/IP). Address validated by geocoding + map pin (store lat/lng).
- **Real-time:** WebSocket (Socket.IO) for order chat and status changes; fall back to polling + push/SMS notifications.

---

## 2. Database Design (PostgreSQL)

### Entity overview
```mermaid
erDiagram
  USERS ||--o{ ADDRESSES : has
  USERS ||--o{ SHOPS : owns
  SHOPS ||--o{ ITEMS : sells
  USERS ||--o{ CARTS : has
  CARTS ||--o{ CART_ITEMS : contains
  SHOPS ||--o{ ORDERS : receives
  USERS ||--o{ ORDERS : places
  ORDERS ||--o{ ORDER_ITEMS : contains
  ORDERS ||--o{ ORDER_STATUS_HISTORY : logs
  ORDERS ||--o| DELIVERIES : fulfilled_by
  CONVERSATIONS ||--o{ MESSAGES : contains
  USERS ||--o{ WISHLIST_ITEMS : saves
  ITEMS ||--o{ WISHLIST_ITEMS : in
```

### Tables

**users**
| column | type | notes |
|---|---|---|
| id | uuid PK | |
| full_name | varchar | |
| email | varchar UNIQUE NULL | at least one of email/phone required (CHECK) |
| phone | varchar UNIQUE NULL | E.164 format |
| password_hash | varchar NULL | null if OTP-only login |
| role | enum(consumer, owner, admin) | |
| status | enum(pending_verification, active, suspended) | |
| email_verified_at, phone_verified_at | timestamptz | |
| created_at, updated_at | timestamptz | |

**otp_codes** (or Redis only)
id, target (phone/email), channel (sms/email), purpose (register/login/reset_password), code_hash, attempts, expires_at, consumed_at, created_at.

**addresses**
id, user_id FK, label (Home/Office), line1, line2, area, city, district, postcode, `location geography(Point)`, is_default, created_at.

**shops**
| column | notes |
|---|---|
| id, owner_id FK users | an owner may have 1..n shops |
| name, slug, description, phone, logo_url, cover_url | |
| line1, area, city, district, postcode | address text for address-wise search |
| location geography(Point) | GIST index — location search |
| offers_pickup bool, offers_delivery bool | |
| delivery_radius_km, delivery_fee, min_order_amount | |
| opening_hours jsonb, is_open bool | |
| status enum(pending_approval, active, suspended) | admin approves |
| created_at, updated_at | |

**categories** — id, name, parent_id (optional, admin-managed).
**units** — id, name (kg, g, litre, ml, piece, dozen, packet). Used for listed items; custom items may also type a free unit.

**items**
id, shop_id FK, category_id FK, name, description, unit_id FK, unit_size (e.g. 1, 500), price numeric(10,2), stock_qty NULL, is_available bool, image_url, `deleted_at` (soft delete = "remove item", keeps old orders valid), created_at, updated_at.
Index: `(shop_id, is_available)`, trigram index on `name` for search.

**carts** — id, consumer_id, shop_id, UNIQUE(consumer_id, shop_id). One cart per shop.
**cart_items**
id, cart_id FK, `item_id FK NULL`, `custom_name NULL`, `custom_unit NULL`, quantity numeric, note.
CHECK: `item_id IS NOT NULL OR custom_name IS NOT NULL` → this is how custom items live in the cart.

**orders**
| column | notes |
|---|---|
| id, order_no (human readable, e.g. ORD-2026-000123) | |
| consumer_id, shop_id | |
| status | see state machine below |
| fulfillment_type enum(pickup, delivery) | consumer prefers, owner confirms |
| delivery_address jsonb | **snapshot** of address at order time |
| consumer_note | additional instructions |
| subtotal, delivery_fee, discount, total | computed when owner finalizes |
| revision int | increments each time owner re-submits final order |
| finalized_at, agreed_at, completed_at, cancelled_at, cancel_reason | |
| created_at, updated_at | |

**order_items**
| column | notes |
|---|---|
| id, order_id FK | |
| item_id FK NULL | null ⇒ custom item |
| is_custom bool | |
| name, unit | **snapshot** (copied from item or typed by consumer) |
| requested_qty | what consumer asked |
| final_qty | set by owner on finalize |
| unit_price NULL | null for custom items until owner prices them |
| line_total | |
| line_status enum(pending, confirmed, unavailable, substituted) | |
| owner_note, added_by enum(consumer, owner) | consumer can add items during negotiation |

**order_status_history** — id, order_id, from_status, to_status, changed_by (user_id), note, created_at. (Audit trail + timeline UI.)

**deliveries**
order_id PK/FK, type (pickup/delivery), scheduled_at, rider_name, rider_phone, status enum(pending, ready, out_for_delivery, delivered, picked_up, failed), delivered_at, proof_note.

**conversations** — id, shop_id, consumer_id, order_id NULL (NULL = general pre-order query to shop), created_at.
**messages** — id, conversation_id, sender_id, body, attachment_url NULL, read_at, created_at.
→ covers "Owner/Consumer add comments/query", both on an order and before ordering.

**wishlist_items** — id, consumer_id, item_id NULL, shop_id NULL, created_at, UNIQUE(consumer_id, item_id). (Save items, optionally favourite shops.)

**notifications** — id, user_id, type, title, body, data jsonb, read_at, created_at.

**audit_logs** (admin) — id, actor_id, action, entity_type, entity_id, meta jsonb, created_at.

### Key indexes
- `shops.location` GIST; `shops(city, area)` btree; `items.name` GIN trigram (`pg_trgm`).
- `orders(shop_id, status, created_at)` for owner order list; `orders(consumer_id, created_at)`.
- `messages(conversation_id, created_at)`.

### Search queries
- **Location-wise:** `WHERE ST_DWithin(shops.location, :userPoint, :radius_m) ORDER BY ST_Distance(...)`.
- **Address-wise:** filter by district/city/area (dropdowns) + trigram match on area text.
- **Item search:** join items→shops, trigram/full-text on item name, filter by nearby shops.

---

## 3. Order Workflow (state machine)

```mermaid
stateDiagram-v2
  [*] --> REQUESTED: consumer submits cart (listed + custom items)
  REQUESTED --> UNDER_REVIEW: owner opens / starts editing
  UNDER_REVIEW --> FINALIZED: owner sets prices, qty, availability, fee → "Submit final order"
  FINALIZED --> AGREED: consumer agrees
  FINALIZED --> UNDER_REVIEW: consumer requests changes (comment / add item) → revision+1
  FINALIZED --> CANCELLED: consumer rejects
  REQUESTED --> CANCELLED: consumer or owner cancels
  UNDER_REVIEW --> CANCELLED
  AGREED --> PREPARING: owner starts packing
  PREPARING --> READY_FOR_PICKUP: pickup
  PREPARING --> OUT_FOR_DELIVERY: home delivery
  READY_FOR_PICKUP --> COMPLETED: picked up / paid
  OUT_FOR_DELIVERY --> COMPLETED: delivered / paid
  COMPLETED --> [*]
  CANCELLED --> [*]
```

Rules:
- Comments are allowed in every non-terminal state.
- Consumer can add/remove items (listed or custom) only in REQUESTED / UNDER_REVIEW.
- Owner **must** price every custom item (or mark it unavailable) before FINALIZED is allowed.
- After AGREED, order lines are locked; only status/delivery fields change.
- Every transition writes `order_status_history` and sends a notification.
- Enforce transitions in one backend service (`OrderStateMachine`) — never trust the client.

### End-to-end flow
1. **Register** (mobile or email) → OTP → choose role (consumer/owner) → add address (map pin).
2. **Owner** creates shop → admin approves → owner adds/updates/removes items.
3. **Consumer** home page → search by location/address/item → open shop → add listed items to cart **or** type a custom item (name, unit, qty) → add note → place order (choose pickup/delivery).
4. Owner sees it in **Order list** (tabs: New, In review, Awaiting agreement, Active, Completed, Cancelled).
5. Both chat on the order; owner edits lines, prices custom items, sets delivery fee → **Submit final order**.
6. Consumer reviews the final bill → **Agree** (or request change / reject).
7. Owner prepares → marks Ready for pickup or Out for delivery → Completed.
8. Consumer can save items to **Wishlist** and re-order later.

---

## 4. Screens per role

- **Public:** Home (nearby shops, categories, search bar), Search results (map + list), Shop page, Login, Register, OTP verify.
- **Consumer:** Cart (per shop, with "Add custom item" form), Checkout, My orders, Order detail (timeline + chat + Agree button), Wishlist, Addresses, Profile.
- **Owner:** Dashboard, My shop (profile, hours, delivery settings), Items (add/edit/remove, toggle availability), Order list, Order detail (editable lines, price custom items, Submit final order, status buttons), Messages.
- **Admin:** Users (suspend/verify), Shop approvals, Categories/units, Orders overview, Reports/complaints, Audit log.

## 5. API outline (REST)
```
POST /auth/register | /auth/otp/send | /auth/otp/verify | /auth/login | /auth/refresh
GET/POST/PATCH/DELETE /me/addresses
GET  /shops?lat=&lng=&radius=&city=&area=&q=      GET /shops/:id   GET /items/search?q=&lat=&lng=
POST/PATCH /owner/shops   POST/PATCH/DELETE /owner/shops/:id/items
GET/POST/PATCH/DELETE /cart/:shopId/items         (body: item_id OR custom_name+unit+qty)
POST /orders              GET /orders (consumer)   GET /owner/orders?status=
PATCH /owner/orders/:id/items     POST /owner/orders/:id/finalize
POST /orders/:id/agree | /request-change | /cancel
POST /owner/orders/:id/status     (preparing, ready, out_for_delivery, completed)
GET/POST /conversations/:id/messages
GET/POST/DELETE /wishlist
/admin/users, /admin/shops/:id/approve, /admin/categories, /admin/reports
```

## 6. Build phases
1. **Foundation:** project setup, DB migrations, auth + OTP, roles, addresses.
2. **Shop & items:** owner shop CRUD, item CRUD, admin shop approval.
3. **Discovery:** home page, location/address/item search (PostGIS).
4. **Cart & orders:** cart with custom items, order placement, state machine, owner order list.
5. **Negotiation:** comments/chat, owner finalize, consumer agree/request change, notifications.
6. **Fulfilment:** pickup/delivery tracking, completion.
7. **Extras:** wishlist, admin reports, analytics; later online payments, ratings/reviews, mobile app.

## 7. Verification
- Seed script: 1 admin, 2 owners with shops + items in different areas, 2 consumers with addresses.
- Unit tests for `OrderStateMachine` (every allowed and forbidden transition; finalize blocked while a custom item is unpriced).
- Integration/API tests for OTP (expiry, attempts), search radius results, cart with custom items.
- E2E (Playwright) happy path: register → OTP → search → cart with 1 listed + 1 custom item → owner prices & finalizes → consumer agrees → delivered → completed; plus request-change and cancel paths.
