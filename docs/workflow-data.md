# Mudikhana — Working Flow and Step-wise Data Changes

> Companion to [`draft.md`](../draft.md) (§1 Auth, §2 Database, §3 Order Workflow, §5 API).
> This file follows one example from registration to a completed order and shows, at every step,
> **which table gets a row inserted, updated or deleted, and with what values**.
> When the workflow or schema in `draft.md` changes, update this file too.

**Legend:** **I** = insert, **U** = update, **D** = delete, — = no DB write.
Columns not shown keep their previous value. `created_at` / `updated_at` are set automatically and are left out.
Times are written as `T+…` from the moment the order is placed.

---

## 0. Example data used throughout

| Who / what | id | Details |
|---|---|---|
| Admin | `u-a1` | Seeded, roles `consumer, admin` |
| Owner | `u-o1` | Karim, `+8801711000001` |
| Consumer | `u-c1` | Rahim, `+8801811000002` |
| Shop | `s1` | "Karim Store", Dhanmondi; pickup + delivery; `delivery_radius_km = 3`, `delivery_fee = 30`, `min_order_amount = 200` |
| Item | `i1` | Miniket rice, 1 kg, price 80, `stock_qty = 50` (tracked) |
| Item | `i2` | Farm eggs, 1 dozen, price 150, `stock_qty = null` (not tracked) |
| Item | `i3` | Duck eggs, 1 dozen, price 220, `stock_qty = null` |
| Custom item | — | "Radhuni mustard oil", 1 litre (the shop does not list it) |

---

## 1. Overview — every step at a glance

| # | Actor | Action | API | Tables written | Order status after |
|---|---|---|---|---|---|
| 1 | Consumer | Register | `POST /auth/register` | **I** users, **I** user_roles · Redis OTP key | — |
| 2 | Consumer | Verify OTP | `POST /auth/otp/verify` | **U** users · Redis OTP key deleted | — |
| 3 | Consumer | Add address | `POST /me/addresses` | **I** addresses | — |
| 4 | Owner | Open a shop | `POST /owner/shops` | **I** shops, **I** user_roles (`owner`) | — |
| 5 | Admin | Approve shop | `POST /admin/shops/:id/approve` | **U** shops, **I** audit_logs, **I** notifications | — |
| 6 | Owner | Add items | `POST /owner/shops/:id/items` | **I** items | — |
| 7 | Consumer | Search shops / items | `GET /shops`, `GET /items/search` | — (read only) | — |
| 8 | Consumer | Add listed + custom items to cart | `POST /cart/:shopId/items` | **I** carts, **I** cart_items | — |
| 9 | Consumer | Place order | `POST /orders` | **I** orders, **I** order_items, **I** order_status_history, **I** notifications, **D** carts + cart_items | `REQUESTED` |
| 10 | Owner | Start review | `POST /owner/orders/:id/start-review` | **U** orders, **I** order_status_history, **I** notifications | `UNDER_REVIEW` |
| 11 | Both | Chat on the order | `POST /conversations`, `POST /conversations/:id/messages` | **I** conversations, **I** messages, **I** notifications | `UNDER_REVIEW` |
| 12 | Consumer | Add a line during review | `POST /orders/:id/items` | **I** order_items, **U** orders (`version`, totals), **I** notifications | `UNDER_REVIEW` |
| 13 | Owner | Confirm, price, substitute lines | `PATCH /owner/orders/:id/items` | **U/I** order_items, **U** orders (`version`, totals), **I** notifications | `UNDER_REVIEW` |
| 14 | Owner | Submit final order | `POST /owner/orders/:id/finalize` | **U** orders, **I** order_revisions, **I** order_revision_items, **I** order_status_history, **I** notifications | `FINALIZED` |
| 15 | Consumer | Agree to the bill | `POST /orders/:id/agree` | **U** orders, **U** items (stock), **I** deliveries, **I** order_status_history, **I** notifications | `AGREED` |
| 16 | Owner | Start preparing | `POST /owner/orders/:id/status` | **U** orders, **I** order_status_history, **I** notifications | `PREPARING` |
| 17 | Owner | Send out for delivery | `PATCH …/delivery`, `POST …/status` | **U** deliveries, **U** orders, **I** order_status_history, **I** notifications | `OUT_FOR_DELIVERY` |
| 18 | Owner | Mark cash received | `POST /owner/orders/:id/mark-paid` | **U** orders | `OUT_FOR_DELIVERY` |
| 19 | Owner | Complete | `POST /owner/orders/:id/status` | **U** orders, **U** deliveries, **I** order_status_history, **I** notifications | `COMPLETED` |

Alternative paths (request change, cancel, timeout, delivery failed, pickup no-show, re-order, wishlist, report) are in [section 3](#3-alternative-paths).

---

## 2. Happy path, step by step

### Step 1 — Consumer registers

Rahim enters name + phone. Server creates an unverified account and sends an OTP.

**users — I**

| id | full_name | phone | email | password_hash | status | phone_verified_at |
|---|---|---|---|---|---|---|
| u-c1 | Rahim | +8801811000002 | null | (hash) | `pending_verification` | null |

**user_roles — I**

| user_id | role |
|---|---|
| u-c1 | `consumer` |

**Redis (not a table):** `otp:register:+8801811000002 → {code_hash, attempts: 0}`, TTL 5 min; `otp_cooldown:+8801811000002`, TTL 60 s.

### Step 2 — Consumer verifies OTP

**users — U**

| id | status | phone_verified_at |
|---|---|---|
| u-c1 | `pending_verification` → **`active`** | **now** |

Redis OTP key deleted. JWT access + refresh token issued (session/refresh stored in Redis per §1).

### Step 3 — Consumer adds a delivery address

**addresses — I**

| id | user_id | label | line1 | area | city | location | is_default |
|---|---|---|---|---|---|---|---|
| a1 | u-c1 | Home | House 12, Road 5 | Dhanmondi | Dhaka | POINT(90.37 23.74) | true |

### Step 4 — Owner opens a shop

Karim (already registered like steps 1–2) clicks "Open a shop".

**shops — I**

| id | owner_id | name | slug | offers_pickup | offers_delivery | delivery_radius_km | delivery_fee | min_order_amount | is_open | status |
|---|---|---|---|---|---|---|---|---|---|---|
| s1 | u-o1 | Karim Store | karim-store | true | true | 3 | 30 | 200 | true | `pending_approval` |

**user_roles — I**

| user_id | role |
|---|---|
| u-o1 | `owner` |

### Step 5 — Admin approves the shop

**shops — U**

| id | status |
|---|---|
| s1 | `pending_approval` → **`active`** |

**audit_logs — I**

| actor_id | action | entity_type | entity_id | meta |
|---|---|---|---|---|
| u-a1 | `shop.approve` | shop | s1 | `{}` |

**notifications — I**

| user_id | type | title |
|---|---|---|
| u-o1 | `shop_approved` | Your shop is live |

### Step 6 — Owner adds items

**items — I** (3 rows)

| id | shop_id | name | unit_id | unit_size | price | stock_qty | is_available | deleted_at |
|---|---|---|---|---|---|---|---|---|
| i1 | s1 | Miniket rice | kg | 1 | 80 | 50 | true | null |
| i2 | s1 | Farm eggs | dozen | 1 | 150 | null | true | null |
| i3 | s1 | Duck eggs | dozen | 1 | 220 | null | true | null |

Editing an item → **U** items. Removing an item → **U** `items.deleted_at = now` (soft delete, never a real delete).

### Step 7 — Consumer searches

Read only: `shops WHERE status = 'active' AND ST_DWithin(location, :point, :radius)`; items with `deleted_at IS NULL AND is_available`. No rows written.

### Step 8 — Consumer fills the cart

Rahim adds 2 kg rice and types a custom item.

**carts — I**

| id | consumer_id | shop_id |
|---|---|---|
| c1 | u-c1 | s1 |

**cart_items — I** (2 rows)

| id | cart_id | item_id | custom_name | custom_unit | quantity | note |
|---|---|---|---|---|---|---|
| ci1 | c1 | i1 | null | null | 2 | |
| ci2 | c1 | **null** | Radhuni mustard oil | litre | 1 | "1 litre bottle please" |

CHECK: exactly one of `item_id` / `custom_name` is set.

### Step 9 — Consumer places the order (→ REQUESTED)

Chooses **delivery** to address `a1` (inside the 3 km radius). All in **one transaction**:

**orders — I**

| id | order_no | consumer_id | shop_id | status | fulfillment_type | delivery_address | subtotal | delivery_fee | total | version | revision | agreed_revision | payment_status | expires_at |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| o1 | ORD-2026-000123 | u-c1 | s1 | `REQUESTED` | delivery | `{snapshot of a1}` | 160 | 30 | 190 | 1 | 0 | null | unpaid | **T+24h** |

`subtotal = 160` counts only priced lines (2 × 80); the custom line has no price yet. 160 < `min_order_amount` 200, so the consumer sees a **warning** only — the rule is enforced at finalize.

**order_items — I** (copied from the cart, with name/unit/price snapshots)

| id | item_id | is_custom | name | unit | requested_qty | final_qty | unit_price | line_total | line_status | added_by | substitute_for_id |
|---|---|---|---|---|---|---|---|---|---|---|---|
| ol1 | i1 | false | Miniket rice | 1 kg | 2 | null | 80 | 160 | `pending` | consumer | null |
| ol2 | null | **true** | Radhuni mustard oil | litre | 1 | null | **null** | null | `pending` | consumer | null |

**order_status_history — I**

| order_id | from_status | to_status | changed_by | note |
|---|---|---|---|---|
| o1 | null | `REQUESTED` | u-c1 | |

**notifications — I** → `u-o1` "New order ORD-2026-000123".

**carts / cart_items — D** — cart `c1` and its lines are deleted.

### Step 10 — Owner starts review (→ UNDER_REVIEW)

**orders — U**

| id | status | expires_at |
|---|---|---|
| o1 | `REQUESTED` → **`UNDER_REVIEW`** | T+24h → **null** (no timeout in review) |

**order_status_history — I**: `REQUESTED → UNDER_REVIEW`, `changed_by = u-o1`.
**notifications — I** → `u-c1` "Your order is being reviewed".

### Step 11 — Both chat on the order

First message on the order creates its conversation (one per order).

**conversations — I**

| id | shop_id | consumer_id | order_id |
|---|---|---|---|
| cv1 | s1 | u-c1 | o1 |

**messages — I** (one row per message)

| conversation_id | sender_id | body | read_at |
|---|---|---|---|
| cv1 | u-o1 | "Farm eggs may run out, is duck egg ok?" | null |
| cv1 | u-c1 | "Yes, duck eggs are fine." | null |

Reading a message → **U** `messages.read_at`. Each message → **I** notifications for the other side + WebSocket push.

### Step 12 — Consumer adds a line during review

Allowed because the order is in `UNDER_REVIEW` (consumers may edit in REQUESTED / UNDER_REVIEW).

**order_items — I**

| id | item_id | is_custom | name | unit | requested_qty | unit_price | line_total | line_status | added_by |
|---|---|---|---|---|---|---|---|---|---|
| ol3 | i2 | false | Farm eggs | 1 dozen | 1 | 150 | 150 | `pending` | consumer |

**orders — U**

| id | version | subtotal | total |
|---|---|---|---|
| o1 | 1 → **2** | 160 → 310 | 190 → 340 |

### Step 13 — Owner edits lines

Each owner change is one request, bumps `version`, recomputes totals, and notifies the consumer.

| Owner change | order_items write | orders.version |
|---|---|---|
| 13a. Confirm rice, 2 kg @ 80 | **U** ol1: `final_qty = 2`, `line_status = confirmed` | 2 → 3 |
| 13b. Price the custom oil @ 280 | **U** ol2: `final_qty = 1`, `unit_price = 280`, `line_total = 280`, `line_status = confirmed`, `owner_note = "1 L bottle"` | 3 → 4 |
| 13c. Farm eggs out → substitute duck eggs | **U** ol3: `line_status = substituted` **and I** ol4 (below) | 4 → 5 |

**order_items — after step 13**

| id | item_id | is_custom | name | final_qty | unit_price | line_total | line_status | added_by | substitute_for_id |
|---|---|---|---|---|---|---|---|---|---|
| ol1 | i1 | false | Miniket rice | 2 | 80 | 160 | `confirmed` | consumer | null |
| ol2 | null | true | Radhuni mustard oil | 1 | 280 | 280 | `confirmed` | consumer | null |
| ol3 | i2 | false | Farm eggs | 0 | 150 | 0 | `substituted` | consumer | null |
| ol4 | i3 | false | Duck eggs | 1 | 220 | 220 | `confirmed` | **owner** | **ol3** |

**orders — U**

| id | version | subtotal | delivery_fee | total |
|---|---|---|---|---|
| o1 | **5** | 160 + 280 + 220 = **660** | 30 | **690** |

`substituted` and `unavailable` lines are excluded from the totals.

### Step 14 — Owner submits the final order (→ FINALIZED)

Request body: `{ version: 5 }`. The server checks, **in one transaction**:

| Check | Value | Result |
|---|---|---|
| status is `UNDER_REVIEW` | yes | ok |
| request `version` = `orders.version` | 5 = 5 | ok (else **409**) |
| every custom line priced or `unavailable` | ol2 priced | ok |
| every line resolved (no `pending`) | all resolved | ok |
| at least one billable line | 3 | ok |
| `subtotal ≥ min_order_amount` | 660 ≥ 200 | ok |

**orders — U**

| id | status | revision | finalized_at | expires_at |
|---|---|---|---|---|
| o1 | `UNDER_REVIEW` → **`FINALIZED`** | 0 → **1** | now | **now + 48h** |

**order_revisions — I** (bill header snapshot)

| id | order_id | revision | fulfillment_type | delivery_address | subtotal | delivery_fee | discount | total |
|---|---|---|---|---|---|---|---|---|
| r1 | o1 | 1 | delivery | `{snapshot}` | 660 | 30 | 0 | 690 |

**order_revision_items — I** (one row per `order_items` line, insert-only)

| id | revision_id | order_item_id | item_id | name | final_qty | unit_price | line_total | line_status | added_by | substitute_for_id |
|---|---|---|---|---|---|---|---|---|---|---|
| ri1 | r1 | ol1 | i1 | Miniket rice | 2 | 80 | 160 | confirmed | consumer | null |
| ri2 | r1 | ol2 | null | Radhuni mustard oil | 1 | 280 | 280 | confirmed | consumer | null |
| ri3 | r1 | ol3 | i2 | Farm eggs | 0 | 150 | 0 | substituted | consumer | null |
| ri4 | r1 | ol4 | i3 | Duck eggs | 1 | 220 | 220 | confirmed | owner | **ri3** |

Note `ri4.substitute_for_id = ri3` — it points inside the same revision, not at `order_items`.

**order_status_history — I**: `UNDER_REVIEW → FINALIZED`, `changed_by = u-o1`.
**notifications — I** → `u-c1` "Final bill ready: ৳690".

### Step 15 — Consumer agrees (→ AGREED)

Request body: `{ revision: 1 }`. Must equal `orders.revision`, else **409**.

**orders — U**

| id | status | agreed_revision | agreed_at | expires_at |
|---|---|---|---|---|
| o1 | `FINALIZED` → **`AGREED`** | **1** | now | **null** |

**items — U** (tracked stock only)

| id | stock_qty |
|---|---|
| i1 | 50 → **48** |

`i2`, `i3` have `stock_qty = null` → untouched. If a tracked item reaches 0, `is_available = false`.

**deliveries — I**

| order_id | scheduled_at | rider_name | rider_phone | attempts | failure_reason | delivered_at |
|---|---|---|---|---|---|---|
| o1 | null | null | null | 0 | null | null |

**order_status_history — I**: `FINALIZED → AGREED`, `changed_by = u-c1`.
**notifications — I** → `u-o1` "Order agreed".

From now on `order_items` is **locked** and matches `order_revision_items` of revision 1.

### Step 16 — Owner starts preparing (→ PREPARING)

**orders — U**: `status AGREED → PREPARING`.
**order_status_history — I**: `AGREED → PREPARING`, `u-o1`. **notifications — I** → `u-c1`.

### Step 17 — Out for delivery (→ OUT_FOR_DELIVERY)

**deliveries — U**

| order_id | scheduled_at | rider_name | rider_phone | attempts |
|---|---|---|---|---|
| o1 | today 17:00 | Sabbir | +8801911000003 | 0 → **1** |

**orders — U**: `status PREPARING → OUT_FOR_DELIVERY`.
**order_status_history — I**, **notifications — I** → `u-c1` "Your order is on the way".

(For a **pickup** order this step is instead `PREPARING → READY_FOR_PICKUP`, with no deliveries update.)

### Step 18 — Owner marks cash received

**orders — U**

| id | payment_status | paid_at |
|---|---|---|
| o1 | unpaid → **paid** | now |

No status change and no history row (payment is not a transition).

### Step 19 — Owner completes (→ COMPLETED)

Allowed only because `payment_status = paid`.

**orders — U**

| id | status | completed_at |
|---|---|---|
| o1 | `OUT_FOR_DELIVERY` → **`COMPLETED`** | now |

**deliveries — U**: `delivered_at = now`, `proof_note = "Handed to Rahim"`.
**order_status_history — I**: `OUT_FOR_DELIVERY → COMPLETED`. **notifications — I** → `u-c1` "Order completed".

### Final timeline (`order_status_history` for o1)

| # | from_status | to_status | changed_by |
|---|---|---|---|
| 1 | null | REQUESTED | u-c1 |
| 2 | REQUESTED | UNDER_REVIEW | u-o1 |
| 3 | UNDER_REVIEW | FINALIZED | u-o1 |
| 4 | FINALIZED | AGREED | u-c1 |
| 5 | AGREED | PREPARING | u-o1 |
| 6 | PREPARING | OUT_FOR_DELIVERY | u-o1 |
| 7 | OUT_FOR_DELIVERY | COMPLETED | u-o1 |

---

## 3. Alternative paths

### 3a. Consumer requests a change after finalize (FINALIZED → UNDER_REVIEW → FINALIZED again)

| Step | Action | Writes |
|---|---|---|
| 1 | Consumer: "Make rice 3 kg" (`POST /orders/:id/request-change`, reason required) | **U** orders: `FINALIZED → UNDER_REVIEW`, `expires_at = null` · **I** messages (the reason) · **I** order_status_history · **I** notifications |
| 2 | Consumer edits rice qty | **U** order_items ol1: `requested_qty = 3`, `line_status = pending` · **U** orders: `version 5 → 6`, totals |
| 3 | Owner confirms 3 kg | **U** order_items ol1: `final_qty = 3`, `line_total = 240`, `confirmed` · **U** orders: `version 6 → 7`, `subtotal = 740`, `total = 770` |
| 4 | Owner finalizes with `version = 7` | **U** orders: `FINALIZED`, `revision 1 → 2`, `expires_at = now+48h` · **I** order_revisions r2 · **I** 4 × order_revision_items (for r2) · **I** history · **I** notifications |

Revision `r1` and its rows are **not touched**. The consumer's bill shows r2 vs r1 (rice 2 → 3 kg). If the consumer had clicked Agree on the old screen with `revision = 1`, the server returns **409**.

If the owner reopens instead (`POST /owner/orders/:id/reopen`), step 1 is the same with `changed_by = u-o1` and no reason required.

### 3b. Cancel

| When | Who | Writes |
|---|---|---|
| REQUESTED / UNDER_REVIEW / FINALIZED | consumer or owner | **U** orders: `status = CANCELLED`, `cancelled_at`, `cancelled_by`, `cancel_reason`, `expires_at = null` · **I** order_status_history · **I** notifications |
| FINALIZED (consumer rejects the bill) | consumer | Same as above, `cancelled_by = consumer` |
| AGREED / PREPARING (owner cannot fulfil) | owner, **reason required** | Same as above **plus U items**: restore tracked stock (`i1.stock_qty 48 → 50`; set `is_available = true` if it was 0) |

### 3c. Timeout (scheduled job, every minute)

| State | Condition | Writes |
|---|---|---|
| REQUESTED | `expires_at` (T+24h) passed, owner never started review | **U** orders: `CANCELLED`, `cancelled_by = system`, `cancel_reason = "timeout"` · **I** order_status_history with **`changed_by = null`** · **I** notifications (both sides) |
| FINALIZED | `expires_at` (finalize + 48h) passed, no answer | same as above |
| either | half the deadline passed | **I** notifications (reminder only, no status change) |

Job query uses the index `orders(status, expires_at)`.

### 3d. Delivery failed and retried

| Step | Writes | Status |
|---|---|---|
| Rider cannot reach consumer | **U** deliveries: `failure_reason = "Phone off"` · **U** orders · **I** history · **I** notifications | OUT_FOR_DELIVERY → `DELIVERY_FAILED` |
| Owner retries | **U** deliveries: `attempts 1 → 2`, new `scheduled_at`, `failure_reason = null` · **U** orders · **I** history | DELIVERY_FAILED → `OUT_FOR_DELIVERY` |
| Delivered + paid | as steps 18–19 | → `COMPLETED` |
| Or owner gives up | as 3b (after AGREED: reason + stock restore) | DELIVERY_FAILED → `CANCELLED` |

### 3e. Pickup no-show

Order with `fulfillment_type = pickup` in `READY_FOR_PICKUP`. There is no automatic timeout; the owner cancels manually ("consumer did not come") → writes as in 3b after AGREED (reason required, tracked stock restored).

### 3f. Re-order, wishlist, report

| Action | API | Writes |
|---|---|---|
| Re-order a past order | `POST /orders/:id/reorder` | **I** carts (if none for that shop) · **I** cart_items: one per `confirmed` order line — listed lines use `item_id` (skipped if the item is now deleted or unavailable), custom lines copy `custom_name` / `custom_unit` |
| Save item to wishlist | `POST /wishlist` `{item_id}` | **I** wishlist_items (`item_id` set, `shop_id` null) |
| Save shop to wishlist | `POST /wishlist` `{shop_id}` | **I** wishlist_items (`shop_id` set, `item_id` null) |
| Report a shop/user/order/item/message | `POST /reports` | **I** reports (`status = open`) |
| Admin resolves the report | `POST /admin/reports/:id/resolve` | **U** reports: `status = resolved/dismissed`, `resolved_by`, `resolution_note`, `resolved_at` · **I** audit_logs |
| Admin suspends a user | `POST /admin/users/:id/suspend` | **U** users: `status = suspended` · **I** audit_logs |

---

## 4. Which step touches which table

| Table | Written in steps |
|---|---|
| users | 1 (I), 2 (U), admin suspend (U) |
| user_roles | 1 (I consumer), 4 (I owner) |
| addresses | 3 (I) |
| shops | 4 (I), 5 (U status) |
| categories, units | admin only (seed / admin panel) |
| items | 6 (I/U, soft delete), 15 (U stock −), cancel after AGREED (U stock +) |
| carts, cart_items | 8 (I), 9 (D), re-order (I) |
| orders | 9 (I), 10–19 (U), 3a–3e (U) |
| order_items | 9 (I), 12–13 (I/U), 3a (U) — locked after AGREED |
| order_revisions | 14 (I), 3a (I) — insert only |
| order_revision_items | 14 (I), 3a (I) — insert only |
| order_status_history | every status transition (I) — `changed_by` null for timeouts |
| deliveries | 15 (I), 17 (U), 19 (U), 3d (U) |
| conversations | 11 (I, once per order / per shop-consumer pair) |
| messages | 11 (I), request-change reason (I), read (U `read_at`) |
| wishlist_items | 3f (I/D) |
| notifications | every transition, message and line change (I); read (U `read_at`) |
| reports | 3f (I, U) |
| audit_logs | 5, report resolve, user suspend, role changes (I) |
