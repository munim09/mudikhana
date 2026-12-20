# Local Shop Ordering App — System, Database & Workflow Plan

## Context
A marketplace where **Owners** run local shops, **Consumers** order from them (including free-text *custom items* the shop doesn't list), and **Admins** moderate. The core difference from a normal e-commerce app: an order is **negotiated** — the consumer requests, both sides comment, the owner prices custom items and submits a **final order**, and the consumer **agrees** before fulfilment (pickup or home delivery, handled by the owner). The design below is built around that negotiation loop.

**Assumptions (change if needed):**
- Web-first responsive app (mobile app later on the same API).
- Cash on delivery / pay at pickup (no online payment in v1). Currency BDT, amounts `numeric(10,2)`.
- One order = one shop.
- One account can be both consumer and owner (roles are a set, not a single value). Admins are seeded, never self-registered.
- OTPs live in Redis only (short-lived; no DB table).

---

## 1. System Architecture

```
[Web app (Next.js/React)]   [Mobile app later (React Native)]
              \                   /
               REST/JSON API + WebSocket (chat & live status)
                        |
            [Backend: Node.js (NestJS) or Django]
             ├─ Auth module (JWT + OTP)
             ├─ Users / Roles / Addresses
             ├─ Shops / Items (owner)
             ├─ Search (location + text)
             ├─ Cart / Wishlist (consumer)
             ├─ Orders (OrderStateMachine) / Delivery
             ├─ Messages (comments/queries)
             ├─ Notifications (in-app, SMS, email)
             ├─ Scheduled jobs (order timeouts)
             └─ Admin (approvals, reports, audit)
                        |
   PostgreSQL + PostGIS (data, geo search) | Redis (OTP, rate limits, sessions, job queue)
   Object storage (S3/Cloudinary: item & shop images) | SMS gateway + SMTP (OTP & alerts)
   Maps/Geocoding API (address → lat/lng, map pin picker)
```

### Auth
- **Register:** client sends name + phone *or* email (+ optional password). The server creates a `users` row with `status = pending_verification` and role `consumer`, then sends an OTP. Verifying the OTP sets `phone_verified_at`/`email_verified_at` and `status = active`. Unverified accounts older than 24 h are purged by a job.
- **Login:** password, or OTP-only (for accounts without a password). JWT access token (15 min) + refresh token (30 days, stored hashed, revocable on logout).
- **Reset password:** OTP with purpose `reset_password`, then set a new password.
- **Roles:** stored in `user_roles`; every user has `consumer`. Creating the first shop adds `owner`. JWT carries the role list; route guards check it.

### OTP (Redis)
- Key `otp:{purpose}:{target}` → `{code_hash, attempts}`, TTL 5 min. 6 digits, hashed.
- Max 5 wrong attempts (then key deleted), resend cooldown 60 s (`otp_cooldown:{target}`), rate limit per phone/email and per IP (e.g. 5 sends/hour).

### Validation
- Phone in E.164 (`+8801…`), email RFC format; at least one required.
- Address validated by geocoding + map pin (store lat/lng).
- All order transitions validated server-side by `OrderStateMachine` (section 3).

### Real-time
WebSocket (Socket.IO) for order chat and status changes; fall back to polling + SMS/email notifications.

---

## 2. Database Design (PostgreSQL)

The ERD and the table notes below describe the **same** schema; keep them in sync. Every table also has `created_at` (and `updated_at` where rows are mutable) unless shown otherwise.

### ERD
```mermaid
erDiagram
    USERS ||--|{ USER_ROLES : has
    USERS ||--o{ ADDRESSES : has
    USERS ||--o{ SHOPS : owns
    SHOPS ||--o{ ITEMS : sells
    CATEGORIES |o--o{ CATEGORIES : "parent of"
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
    ORDER_ITEMS |o--o{ ORDER_ITEMS : "substituted by"
    ORDERS ||--o{ ORDER_REVISIONS : snapshots
    ORDER_REVISIONS ||--|{ ORDER_REVISION_ITEMS : contains
    ORDER_ITEMS |o--o{ ORDER_REVISION_ITEMS : "copied to"
    ITEMS |o--o{ ORDER_REVISION_ITEMS : references
    ORDER_REVISION_ITEMS |o--o{ ORDER_REVISION_ITEMS : "substituted by"
    ORDERS ||--o{ ORDER_STATUS_HISTORY : logs
    USERS |o--o{ ORDER_STATUS_HISTORY : changes
    ORDERS ||--o| DELIVERIES : "fulfilled by"
    SHOPS ||--o{ CONVERSATIONS : has
    USERS ||--o{ CONVERSATIONS : starts
    ORDERS |o--o{ CONVERSATIONS : about
    CONVERSATIONS ||--o{ MESSAGES : contains
    USERS ||--o{ MESSAGES : sends
    USERS ||--o{ WISHLIST_ITEMS : saves
    ITEMS |o--o{ WISHLIST_ITEMS : "saved as"
    SHOPS |o--o{ WISHLIST_ITEMS : "saved as"
    USERS ||--o{ NOTIFICATIONS : receives
    USERS ||--o{ REPORTS : files
    USERS |o--o{ AUDIT_LOGS : performs

    USERS {
        uuid id PK
        varchar full_name
        varchar email UK "nullable"
        varchar phone UK "nullable E.164"
        varchar password_hash "nullable"
        enum status "pending_verification active suspended"
        timestamptz email_verified_at
        timestamptz phone_verified_at
        timestamptz created_at
        timestamptz updated_at
    }
    USER_ROLES {
        uuid user_id PK
        enum role PK "consumer owner admin"
        timestamptz created_at
    }
    ADDRESSES {
        uuid id PK
        uuid user_id FK
        varchar label
        varchar line1
        varchar line2
        varchar area
        varchar city
        varchar district
        varchar postcode
        geography location "lat lng point"
        bool is_default
        timestamptz created_at
    }
    SHOPS {
        uuid id PK
        uuid owner_id FK
        varchar name
        varchar slug UK
        text description
        varchar phone
        varchar logo_url
        varchar cover_url
        varchar line1
        varchar area
        varchar city
        varchar district
        varchar postcode
        geography location
        bool offers_pickup
        bool offers_delivery
        numeric delivery_radius_km
        numeric delivery_fee
        numeric min_order_amount
        jsonb opening_hours
        bool is_open
        enum status "pending_approval active suspended"
        timestamptz created_at
        timestamptz updated_at
    }
    CATEGORIES {
        uuid id PK
        uuid parent_id FK "nullable"
        varchar name
    }
    UNITS {
        uuid id PK
        varchar name "kg g litre ml piece dozen packet"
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
        numeric stock_qty "nullable means not tracked"
        bool is_available
        varchar image_url
        timestamptz deleted_at "soft delete"
        timestamptz created_at
        timestamptz updated_at
    }
    CARTS {
        uuid id PK
        uuid consumer_id FK
        uuid shop_id FK
        timestamptz updated_at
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
        numeric discount
        numeric total
        int version "bumps on every line change"
        int revision "bumps on every finalize"
        int agreed_revision "nullable"
        enum payment_method "cash"
        enum payment_status "unpaid paid"
        timestamptz paid_at
        timestamptz finalized_at
        timestamptz agreed_at
        timestamptz completed_at
        timestamptz cancelled_at
        enum cancelled_by "consumer owner system admin"
        text cancel_reason
        timestamptz expires_at "nullable timeout deadline"
        timestamptz created_at
        timestamptz updated_at
    }
    ORDER_ITEMS {
        uuid id PK
        uuid order_id FK
        uuid item_id FK "null means custom item"
        uuid substitute_for_id FK "nullable"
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
    ORDER_REVISIONS {
        uuid id PK
        uuid order_id FK
        int revision
        enum fulfillment_type "pickup delivery"
        jsonb delivery_address "snapshot nullable"
        numeric subtotal
        numeric delivery_fee
        numeric discount
        numeric total
        timestamptz created_at
    }
    ORDER_REVISION_ITEMS {
        uuid id PK
        uuid revision_id FK
        uuid order_item_id FK "nullable live line it was copied from"
        uuid item_id FK "null means custom item"
        uuid substitute_for_id FK "nullable line in same revision"
        bool is_custom
        varchar name "snapshot"
        varchar unit "snapshot"
        numeric requested_qty
        numeric final_qty
        numeric unit_price
        numeric line_total
        enum line_status "confirmed unavailable substituted"
        enum added_by "consumer owner"
        text owner_note
    }
    ORDER_STATUS_HISTORY {
        uuid id PK
        uuid order_id FK
        varchar from_status
        varchar to_status
        uuid changed_by FK "null means system"
        text note
        timestamptz created_at
    }
    DELIVERIES {
        uuid order_id PK
        timestamptz scheduled_at
        varchar rider_name
        varchar rider_phone
        int attempts
        text failure_reason
        text proof_note
        timestamptz delivered_at
    }
    CONVERSATIONS {
        uuid id PK
        uuid shop_id FK
        uuid consumer_id FK
        uuid order_id FK "null means general shop query"
        timestamptz created_at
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
        uuid item_id FK "nullable"
        uuid shop_id FK "nullable"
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
        timestamptz created_at
    }
    REPORTS {
        uuid id PK
        uuid reporter_id FK
        enum target_type "shop user order item message"
        uuid target_id
        varchar reason
        text description
        enum status "open resolved dismissed"
        uuid resolved_by FK "nullable"
        text resolution_note
        timestamptz resolved_at
        timestamptz created_at
    }
    AUDIT_LOGS {
        uuid id PK
        uuid actor_id FK "null means system"
        varchar action
        varchar entity_type
        uuid entity_id
        jsonb meta
        timestamptz created_at
    }
```

### Table notes (constraints and behaviour)

**users** — CHECK `email IS NOT NULL OR phone IS NOT NULL`. `password_hash` null ⇒ OTP-only login. Suspended users cannot log in; their shops are hidden.

**user_roles** — PK `(user_id, role)`. `consumer` added at registration, `owner` when the first shop is created, `admin` only by seed/another admin.

**addresses** — one `is_default = true` per user (partial unique index). `location` from the map pin, required for delivery orders.

**shops**
- An owner may have 1..n shops. New shops start `pending_approval`; only `active` shops are searchable or orderable. Owner may add items while pending.
- `is_open` is a manual override (e.g. holiday); `opening_hours` is the normal schedule. A closed shop can still receive orders, flagged "will be reviewed when open".
- `offers_pickup` / `offers_delivery`: at least one must be true (CHECK).

**categories** — admin-managed tree (`parent_id`). **units** — admin-managed list; listed items use `unit_id` + `unit_size` (e.g. 500 g); custom items type a free-text unit.

**items**
- `deleted_at` = "remove item" (soft delete); old orders keep working because order lines snapshot name/unit/price.
- `stock_qty` null ⇒ stock not tracked. When tracked: decremented when an order becomes AGREED, restored if that order is later cancelled. Reaching 0 sets `is_available = false`.
- Indexes: `(shop_id, is_available) WHERE deleted_at IS NULL`, GIN trigram on `name`.

**carts / cart_items**
- `UNIQUE(consumer_id, shop_id)` — one cart per shop.
- CHECK on cart_items: exactly one of `item_id` / `custom_name` is set (custom items require `custom_unit` too).
- The cart for that shop is **deleted** when the order is placed.

**orders**
- `order_no` human readable, e.g. `ORD-2026-000123`.
- `fulfillment_type`: consumer chooses at placement (only options the shop offers). For `delivery`, the address must lie within `delivery_radius_km` (`ST_DWithin`), else only pickup is offered. Owner may switch it during review; the change shows in the final bill.
- `delivery_address`: jsonb **snapshot** of the address at order time.
- `subtotal / delivery_fee / discount / total`: computed by the server on every line change, fixed on finalize.
- `min_order_amount`: shown as a warning at placement (custom items have no price yet); **enforced at finalize**.
- `version`: increments on every line change by either side. Finalize must send the `version` the owner is looking at; mismatch ⇒ `409 Conflict` (the consumer changed something in the meantime).
- `revision`: increments each time the owner **submits a final order**. Agree must send the `revision` the consumer is looking at; mismatch ⇒ `409`. On agree, `agreed_revision = revision`.
- `payment_status`: owner marks `paid` when completing; COMPLETED requires `paid`.
- `expires_at`: deadline for the current waiting state (see timeouts in section 3).

**order_items**
- `item_id` null ⇒ custom item (`is_custom = true`). `name`, `unit` are snapshots.
- `requested_qty` = what consumer asked; `final_qty`, `unit_price`, `line_total` set by owner.
- Substitution: owner marks the original line `substituted` and adds a new line (`added_by = owner`) with `substitute_for_id` pointing at the original.
- `unavailable` lines are excluded from totals.

**order_revisions** — `UNIQUE(order_id, revision)`. Header of one finalized bill: fulfilment type, delivery address and totals as they were at finalize. Its lines are in `order_revision_items`. Revision `orders.agreed_revision` is the exact bill the consumer agreed to (proof for disputes).

**order_revision_items** — line-by-line snapshot of `order_items` for one revision.
- Written in the **same transaction** as the finalize that creates the `order_revisions` row: one row per `order_items` line at that moment, copying every billing column (`unavailable` and `substituted` lines included, so the bill shows what was dropped or replaced).
- **Insert-only**: never updated or deleted (no `updated_at`). Later edits during a request-change go to `order_items` and produce the next revision.
- `order_item_id` links back to the live line (`ON DELETE SET NULL`, because lines removed during a later review are deleted from `order_items`). `UNIQUE(revision_id, order_item_id)`. Comparing two revisions by `order_item_id` gives the "what changed" view on the final bill.
- `substitute_for_id` points at another row of the **same revision** (not at `order_items`), so a snapshot is self-contained.
- `line_status` has no `pending`: finalize only succeeds once every line is resolved.

**order_status_history** — every transition; `changed_by` null when done by a scheduled job. Drives the order timeline UI.

**deliveries** — only fulfilment *details* (who, when, attempts, proof). The fulfilment **status** lives in `orders.status` and the type in `orders.fulfillment_type`; they are not duplicated here. Row created when the order reaches AGREED.

**conversations / messages**
- Partial unique indexes: one general conversation per `(shop_id, consumer_id) WHERE order_id IS NULL`; one conversation per order `(order_id) WHERE order_id IS NOT NULL`.
- Participants: the consumer and the shop owner; admins can read when handling a report.
- Covers "Owner/Consumer add comments/query", both on an order and before ordering.

**wishlist_items** — saves an item **or** a shop. CHECK exactly one of `item_id` / `shop_id` set. Partial unique indexes `(consumer_id, item_id) WHERE item_id IS NOT NULL` and `(consumer_id, shop_id) WHERE shop_id IS NOT NULL`.

**notifications** — in-app list; the same event may also go out by SMS/email depending on type.

**reports** — complaints filed by any user against a shop, user, order, item or message; handled by admins in the admin panel.

**audit_logs** — admin and security-relevant actions (approvals, suspensions, report resolutions, role changes).

### Key indexes
- `shops.location` GIST; `shops(city, area)` btree; `items.name` GIN trigram (`pg_trgm`).
- `orders(shop_id, status, created_at)` for owner order list; `orders(consumer_id, created_at)`; `orders(status, expires_at)` for the timeout job.
- `messages(conversation_id, created_at)`; `notifications(user_id, read_at)`; `reports(status, created_at)`.

### Search queries
Every search returns only `shops.status = 'active'` and items with `deleted_at IS NULL AND is_available`.
- **Location-wise ("near me"):** `WHERE ST_DWithin(shops.location, :userPoint, :radius_m) ORDER BY ST_Distance(...)`. Optional filter **"delivers to me"**: `ST_DWithin(shops.location, :userPoint, shops.delivery_radius_km * 1000) AND offers_delivery`.
- **Address-wise:** filter by district/city/area (dropdowns) + trigram match on area text.
- **Item search:** join items→shops, trigram/full-text on item name, filtered by nearby shops.

---

## 3. Order Workflow (state machine)

```mermaid
stateDiagram-v2
    [*] --> REQUESTED : Consumer places order
    REQUESTED --> UNDER_REVIEW : Owner starts review
    REQUESTED --> CANCELLED : Consumer or owner cancels, or timeout
    UNDER_REVIEW --> FINALIZED : Owner submits final order
    UNDER_REVIEW --> CANCELLED : Consumer or owner cancels
    FINALIZED --> AGREED : Consumer agrees
    FINALIZED --> UNDER_REVIEW : Consumer requests change or owner reopens
    FINALIZED --> CANCELLED : Consumer rejects, or timeout
    AGREED --> PREPARING : Owner starts packing
    AGREED --> CANCELLED : Owner cancels with reason
    PREPARING --> READY_FOR_PICKUP : Pickup order
    PREPARING --> OUT_FOR_DELIVERY : Home delivery
    PREPARING --> CANCELLED : Owner cancels with reason
    READY_FOR_PICKUP --> COMPLETED : Picked up and paid
    READY_FOR_PICKUP --> CANCELLED : Consumer did not come
    OUT_FOR_DELIVERY --> COMPLETED : Delivered and paid
    OUT_FOR_DELIVERY --> DELIVERY_FAILED : Delivery attempt failed
    DELIVERY_FAILED --> OUT_FOR_DELIVERY : Retry delivery
    DELIVERY_FAILED --> CANCELLED : Give up
    COMPLETED --> [*]
    CANCELLED --> [*]
```

### Rules (enforced only in the backend `OrderStateMachine` — never trust the client)
- **Comments** are allowed in every non-terminal state.
- **Line editing**
  - Consumer can add/remove/change items (listed or custom) only in REQUESTED and UNDER_REVIEW.
  - Owner can edit lines (qty, price, unavailable, substitute, add) only in UNDER_REVIEW.
  - Every line change bumps `orders.version` and notifies the other side.
- **Finalize** (UNDER_REVIEW → FINALIZED) requires:
  - every custom line priced or marked `unavailable`; every listed line `confirmed`, `unavailable` or `substituted`;
  - at least one billable line; `subtotal ≥ shop.min_order_amount`;
  - request `version` = current `orders.version`.
  - Effects: `revision += 1`, write `order_revisions` + one `order_revision_items` row per line (same transaction), set `finalized_at`.
- **Agree** (FINALIZED → AGREED) requires request `revision` = current `orders.revision`. Effects: `agreed_revision`, `agreed_at`, decrement tracked stock, create `deliveries` row.
- **Request change / reopen** (FINALIZED → UNDER_REVIEW): consumer must give a reason (posted as a message); owner may also reopen to fix a mistake.
- **After AGREED** order lines are locked; only status, delivery details and payment change. `order_items` then equals the `order_revision_items` of `agreed_revision`.
- **Cancel** always stores `cancelled_by` and `cancel_reason`. Cancelling after AGREED requires a reason and restores tracked stock.
- **Complete** requires `payment_status = paid` (owner confirms cash received).
- Every transition writes `order_status_history`, sends a notification, and pushes a WebSocket event.

### Timeouts (scheduled job, every minute, uses `orders.expires_at`)
| State | Deadline | Action |
|---|---|---|
| REQUESTED | 24 h without owner starting review | CANCELLED (`cancelled_by = system`) |
| FINALIZED | 48 h without consumer answer | CANCELLED (`cancelled_by = system`) |
| READY_FOR_PICKUP | none automatic | owner cancels manually ("consumer did not come") |

Reminders are sent at half the deadline. Durations are config values.

### End-to-end flow
```mermaid
flowchart TD
    A["Register with mobile or email"] --> B["Verify OTP (account becomes consumer)"]
    B --> C{"Wants to sell?"}

    C -->|"Yes: open a shop"| D["Create shop (owner role added)"]
    D --> E["Admin approves shop"]
    E --> F["Add, update, remove items"]
    F -.->|"Shop becomes searchable"| H

    C -->|"No: shop as consumer"| G["Add address with map pin"]
    G --> H["Search shops by location, address or item"]
    H --> I["Open shop page"]
    I --> W["Save item or shop to wishlist"]
    I --> J["Add listed items to cart"]
    I --> K["Add custom item: name, unit, quantity"]
    J --> L["Place order with note, pickup or delivery"]
    K --> L

    L --> M["Order appears in owner order list"]
    M --> M2["Owner starts review"]
    M2 --> N["Owner and consumer comment, consumer may edit items"]
    N --> O["Owner prices custom items, sets qty, substitutes, fee"]
    O --> P["Owner submits final order (new revision)"]
    P --> Q{"Consumer decision"}
    Q -->|"Request change"| N
    Q -->|"Reject or timeout"| X["Order cancelled"]
    Q -->|"Agree"| R["Owner prepares order"]
    R -->|"Owner cannot fulfil"| X
    R --> S{"Fulfilment type"}
    S -->|"Pickup"| T["Ready for pickup"]
    S -->|"Delivery"| U["Out for delivery"]
    T -->|"Consumer did not come"| X
    U -->|"Attempt failed"| U2["Delivery failed"]
    U2 -->|"Retry"| U
    U2 -->|"Give up"| X
    T --> V["Paid and completed"]
    U --> V
```

Steps in text:
1. **Register** (mobile or email) → OTP → account is a consumer → add address (map pin).
2. **Owner:** "Open a shop" adds the owner role → create shop → admin approves → owner adds/updates/removes items.
3. **Consumer** home page → search by location/address/item → open shop → add listed items to cart **or** type a custom item (name, unit, qty) → add note → place order (choose pickup/delivery; delivery only if inside the shop's radius). The cart is cleared.
4. Owner sees it in **Order list** (tabs: New = REQUESTED, In review = UNDER_REVIEW, Awaiting agreement = FINALIZED, Active = AGREED / PREPARING / READY_FOR_PICKUP / OUT_FOR_DELIVERY / DELIVERY_FAILED, Completed, Cancelled) and clicks **Start review**.
5. Both chat on the order; consumer may still edit items; owner edits lines, prices custom items, substitutes, sets delivery fee → **Submit final order** (new revision: the bill and every line are snapshotted into `order_revisions` / `order_revision_items`).
6. Consumer reviews the final bill (with changes since the previous revision highlighted) → **Agree** (or request change / reject). No answer in 48 h cancels the order.
7. Owner prepares → Ready for pickup or Out for delivery (retry if delivery fails) → marks paid → Completed. Owner can cancel with a reason if it cannot be fulfilled.
8. Consumer can save items or shops to **Wishlist** and **re-order** a past order (copies its lines into the cart).
9. Anyone can **report** a shop, user, order, item or message; admins resolve reports.

---

## 4. Screens per role

- **Public:** Home (nearby shops, categories, search bar), Search results (map + list, "delivers to me" filter), Shop page, Login, Register, OTP verify, Forgot password.
- **Consumer:** Cart (per shop, with "Add custom item" form), Checkout, My orders, Order detail (timeline + chat + edit items while allowed + final bill with Agree / Request change / Reject + revision history), Wishlist, Addresses, Notifications, Profile, "Open a shop".
- **Owner:** Dashboard, My shop (profile, hours, open/closed, delivery settings), Items (add/edit/remove, toggle availability, stock), Order list (tabs above), Order detail (Start review, editable lines, price custom items, substitute, Submit final order, status buttons, mark paid, cancel with reason), Messages.
- **Admin:** Users (suspend/verify), Shop approvals, Categories/units, Orders overview, Reports (complaints queue), Audit log.

## 5. API outline (REST)
```
# Auth
POST /auth/register | /auth/otp/send | /auth/otp/verify | /auth/login | /auth/refresh | /auth/logout
POST /auth/password/reset          (OTP purpose reset_password + new password)

# Profile & addresses
GET/PATCH /me                      GET/POST/PATCH/DELETE /me/addresses

# Catalogue & search
GET  /categories   GET /units
GET  /shops?lat=&lng=&radius=&delivers_to_me=&city=&area=&q=      GET /shops/:id
GET  /items/search?q=&lat=&lng=
POST /uploads                      (signed URL for shop/item images)

# Owner shop & items
POST/PATCH /owner/shops            POST/PATCH/DELETE /owner/shops/:id/items

# Cart & wishlist
GET/POST/PATCH/DELETE /cart/:shopId/items      (body: item_id OR custom_name+custom_unit+qty)
GET/POST/DELETE /wishlist                      (body: item_id OR shop_id)

# Orders — consumer
POST /orders                       GET /orders     GET /orders/:id
POST/PATCH/DELETE /orders/:id/items            (REQUESTED / UNDER_REVIEW only; returns new version)
GET  /orders/:id/revisions         GET /orders/:id/revisions/:revision   (bill + lines snapshot)
POST /orders/:id/agree             (body: revision)
POST /orders/:id/request-change    (body: reason)
POST /orders/:id/cancel            (body: reason)
POST /orders/:id/reorder           (copies lines into cart)

# Orders — owner
GET  /owner/orders?status=         GET /owner/orders/:id
GET  /owner/orders/:id/revisions   GET /owner/orders/:id/revisions/:revision
POST /owner/orders/:id/start-review
PATCH /owner/orders/:id/items      (UNDER_REVIEW only; returns new version)
POST /owner/orders/:id/finalize    (body: version)
POST /owner/orders/:id/reopen
POST /owner/orders/:id/status      (preparing, ready_for_pickup, out_for_delivery, delivery_failed, completed)
PATCH /owner/orders/:id/delivery   (rider, schedule, failure reason, proof)
POST /owner/orders/:id/mark-paid
POST /owner/orders/:id/cancel      (body: reason)

# Messages, notifications, reports
POST /conversations                (body: shop_id, optional order_id; returns existing if present)
GET  /conversations                GET/POST /conversations/:id/messages
GET  /notifications                POST /notifications/:id/read | /notifications/read-all
POST /reports

# Admin
/admin/users, /admin/users/:id/suspend, /admin/shops/:id/approve, /admin/categories, /admin/units,
/admin/orders, /admin/reports, /admin/reports/:id/resolve, /admin/audit-logs
```
Transition endpoints return `409 Conflict` when the order's state, `version` or `revision` does not match.

## 6. Build phases
1. **Foundation:** project setup, DB migrations, auth + OTP, roles, addresses.
2. **Shop & items:** owner shop CRUD, item CRUD, image upload, admin shop approval.
3. **Discovery:** home page, location/address/item search (PostGIS).
4. **Cart & orders:** cart with custom items, order placement, state machine, owner order list.
5. **Negotiation:** comments/chat, owner finalize (version check), revisions with line snapshots, consumer agree/request change (revision check), notifications, timeout job.
6. **Fulfilment:** pickup/delivery tracking, delivery failure/retry, payment marking, completion, stock updates.
7. **Extras:** wishlist, re-order, reports, admin audit/analytics; later online payments, ratings/reviews, mobile app.

## 7. Verification
- Seed script: 1 admin, 2 owners with shops + items in different areas, 2 consumers with addresses (one of them also an owner).
- Unit tests for `OrderStateMachine`:
  - every allowed and forbidden transition;
  - finalize blocked while a custom item is unpriced, below min order, or with a stale `version`;
  - agree blocked with a stale `revision`;
  - finalize writes one `order_revision_items` row per line (incl. unavailable/substituted, substitution links inside the revision); a later request-change + edit leaves earlier revision rows unchanged;
  - complete blocked while unpaid;
  - stock decremented on agree and restored on cancel after agree.
- Timeout job tests: REQUESTED and FINALIZED orders auto-cancel after their deadline.
- Integration/API tests for OTP (expiry, attempts, cooldown), search radius and "delivers to me", delivery address outside radius rejected, cart with custom items, wishlist item/shop uniqueness.
- E2E (Playwright) happy path: register → OTP → search → cart with 1 listed + 1 custom item → owner starts review, prices & finalizes → consumer agrees → delivered → paid → completed; plus request-change, cancel, delivery-failed-then-retry and pickup no-show paths.
