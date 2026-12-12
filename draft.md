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

### ERD
```mermaid
erDiagram
    USERS ||--o{ OTP_CODES : requests
    USERS ||--o{ ADDRESSES : has
    USERS ||--o{ SHOPS : owns
    SHOPS ||--o{ ITEMS : sells
    CATEGORIES ||--o{ ITEMS : groups
    UNITS ||--o{ ITEMS : measures
    USERS ||--o{ CARTS : has
    SHOPS ||--o{ CARTS : receives
    CARTS ||--o{ CART_ITEMS : contains
    ITEMS |o--o{ CART_ITEMS : references
    USERS ||--o{ ORDERS : places
    SHOPS ||--o{ ORDERS : receives
    ORDERS ||--|{ ORDER_ITEMS : contains
    ITEMS |o--o{ ORDER_ITEMS : references
    ORDERS ||--o{ ORDER_STATUS_HISTORY : logs
    ORDERS ||--o| DELIVERIES : "fulfilled by"
    SHOPS ||--o{ CONVERSATIONS : has
    USERS ||--o{ CONVERSATIONS : starts
    ORDERS |o--o{ CONVERSATIONS : about
    CONVERSATIONS ||--o{ MESSAGES : contains
    USERS ||--o{ MESSAGES : sends
    USERS ||--o{ WISHLIST_ITEMS : saves
    ITEMS ||--o{ WISHLIST_ITEMS : "saved as"
    USERS ||--o{ NOTIFICATIONS : receives
    USERS ||--o{ AUDIT_LOGS : performs

    USERS {
        uuid id PK
        varchar full_name
        varchar email UK "nullable"
        varchar phone UK "nullable"
        varchar password_hash "nullable"
        enum role "consumer owner admin"
        enum status "pending_verification active suspended"
        timestamptz email_verified_at
        timestamptz phone_verified_at
        timestamptz created_at
    }
    OTP_CODES {
        uuid id PK
        uuid user_id FK "nullable"
        varchar target "phone or email"
        enum channel "sms email"
        enum purpose "register login reset_password"
        varchar code_hash
        int attempts
        timestamptz expires_at
        timestamptz consumed_at
    }
    ADDRESSES {
        uuid id PK
        uuid user_id FK
        varchar label
        varchar line1
        varchar area
        varchar city
        varchar district
        varchar postcode
        geography location "lat lng point"
        bool is_default
    }
    SHOPS {
        uuid id PK
        uuid owner_id FK
        varchar name
        varchar slug UK
        varchar phone
        varchar area
        varchar city
        varchar district
        geography location
        bool offers_pickup
        bool offers_delivery
        numeric delivery_radius_km
        numeric delivery_fee
        numeric min_order_amount
        jsonb opening_hours
        enum status "pending_approval active suspended"
    }
    CATEGORIES {
        uuid id PK
        uuid parent_id FK "nullable"
        varchar name
    }
    UNITS {
        uuid id PK
        varchar name "kg g litre piece dozen"
    }
    ITEMS {
        uuid id PK
        uuid shop_id FK
        uuid category_id FK
        uuid unit_id FK
        varchar name
        text description
        numeric unit_size
        numeric price
        numeric stock_qty "nullable"
        bool is_available
        varchar image_url
        timestamptz deleted_at "soft delete"
    }
    CARTS {
        uuid id PK
        uuid consumer_id FK
        uuid shop_id FK
    }
    CART_ITEMS {
        uuid id PK
        uuid cart_id FK
        uuid item_id FK "null means custom item"
        varchar custom_name "nullable"
        varchar custom_unit "nullable"
        numeric quantity
        text note
    }
    ORDERS {
        uuid id PK
        varchar order_no UK
        uuid consumer_id FK
        uuid shop_id FK
        enum status
        enum fulfillment_type "pickup delivery"
        jsonb delivery_address "snapshot"
        text consumer_note
        numeric subtotal
        numeric delivery_fee
        numeric total
        int revision
        timestamptz finalized_at
        timestamptz agreed_at
        timestamptz completed_at
        timestamptz cancelled_at
    }
    ORDER_ITEMS {
        uuid id PK
        uuid order_id FK
        uuid item_id FK "null means custom item"
        bool is_custom
        varchar name "snapshot"
        varchar unit "snapshot"
        numeric requested_qty
        numeric final_qty
        numeric unit_price "null until owner prices"
        numeric line_total
        enum line_status "pending confirmed unavailable substituted"
        enum added_by "consumer owner"
        text owner_note
    }
    ORDER_STATUS_HISTORY {
        uuid id PK
        uuid order_id FK
        varchar from_status
        varchar to_status
        uuid changed_by FK
        text note
        timestamptz created_at
    }
    DELIVERIES {
        uuid order_id PK
        enum type "pickup delivery"
        timestamptz scheduled_at
        varchar rider_name
        varchar rider_phone
        enum status "pending ready out_for_delivery delivered picked_up failed"
        timestamptz delivered_at
    }
    CONVERSATIONS {
        uuid id PK
        uuid shop_id FK
        uuid consumer_id FK
        uuid order_id FK "null means general shop query"
    }
    MESSAGES {
        uuid id PK
        uuid conversation_id FK
        uuid sender_id FK
        text body
        varchar attachment_url
        timestamptz read_at
        timestamptz created_at
    }
    WISHLIST_ITEMS {
        uuid id PK
        uuid consumer_id FK
        uuid item_id FK
        timestamptz created_at
    }
    NOTIFICATIONS {
        uuid id PK
        uuid user_id FK
        varchar type
        varchar title
        text body
        jsonb data
        timestamptz read_at
    }
    AUDIT_LOGS {
        uuid id PK
        uuid actor_id FK
        varchar action
        varchar entity_type
        uuid entity_id
        jsonb meta
        timestamptz created_at
    }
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
    [*] --> REQUESTED : Consumer places order
    REQUESTED --> UNDER_REVIEW : Owner opens order
    REQUESTED --> CANCELLED : Consumer or owner cancels
    UNDER_REVIEW --> FINALIZED : Owner submits final order
    UNDER_REVIEW --> CANCELLED : Owner cancels
    FINALIZED --> AGREED : Consumer agrees
    FINALIZED --> UNDER_REVIEW : Consumer requests change
    FINALIZED --> CANCELLED : Consumer rejects
    AGREED --> PREPARING : Owner starts packing
    PREPARING --> READY_FOR_PICKUP : Pickup order
    PREPARING --> OUT_FOR_DELIVERY : Home delivery
    READY_FOR_PICKUP --> COMPLETED : Picked up and paid
    OUT_FOR_DELIVERY --> COMPLETED : Delivered and paid
    COMPLETED --> [*]
    CANCELLED --> [*]
```

Each "Consumer requests change" increments `orders.revision`.

Rules:
- Comments are allowed in every non-terminal state.
- Consumer can add/remove items (listed or custom) only in REQUESTED / UNDER_REVIEW.
- Owner **must** price every custom item (or mark it unavailable) before FINALIZED is allowed.
- After AGREED, order lines are locked; only status/delivery fields change.
- Every transition writes `order_status_history` and sends a notification.
- Enforce transitions in one backend service (`OrderStateMachine`) — never trust the client.

### End-to-end flow
```mermaid
flowchart TD
    A["Register with mobile or email"] --> B["Verify OTP"]
    B --> C{"Role"}

    C -->|Owner| D["Create shop"]
    D --> E["Admin approves shop"]
    E --> F["Add, update, remove items"]
    F -.->|"Shop becomes searchable"| H

    C -->|Consumer| G["Add address with map pin"]
    G --> H["Search shops by location or address"]
    H --> I["Open shop page"]
    I --> W["Save item to wishlist"]
    I --> J["Add listed items to cart"]
    I --> K["Add custom item: name, unit, quantity"]
    J --> L["Place order with note, pickup or delivery"]
    K --> L

    L --> M["Order appears in owner order list"]
    M --> N["Owner and consumer comment on order"]
    N --> O["Owner prices custom items, sets qty and fee"]
    O --> P["Owner submits final order"]
    P --> Q{"Consumer decision"}
    Q -->|Request change| N
    Q -->|Reject| X["Order cancelled"]
    Q -->|Agree| R["Owner prepares order"]
    R --> S{"Fulfilment type"}
    S -->|Pickup| T["Ready for pickup"]
    S -->|Delivery| U["Out for delivery"]
    T --> V["Order completed"]
    U --> V
```

Steps in text:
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