# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository state

This repo is in the **design phase**: there is no application code, build system, or tests yet. The only source of truth is `draft.md`, the system / database / workflow plan for a local-shop ordering marketplace (Owners run shops, Consumers order, Admins moderate). There are no build, lint, or test commands until a stack is scaffolded; when one is, update this file.

The tech stack in `draft.md` is still open (NestJS **or** Django backend; Next.js web first, React Native later; PostgreSQL + PostGIS, Redis, S3/Cloudinary, SMS/SMTP, a maps/geocoding API). Confirm the choice with the user before scaffolding.

## Editing `draft.md`

- The ERD (mermaid `erDiagram`) lists every column; the "Table notes" section holds constraints and behaviour for the same tables. Keep them in sync: a column added or renamed in one must change in the other.
- The order workflow appears in several places that must change together: the `stateDiagram-v2`, the Rules and Timeouts lists, the end-to-end `flowchart`, the numbered "Steps in text" (including the owner order-list tab mapping), the API outline, the §7 test list, and the step-wise data walkthrough in `docs/workflow-data.md`.
- Mermaid labels with spaces or punctuation must be quoted (`A["..."]`, `-->|"..."|`) or GitHub rendering breaks.

## Core domain concept (cuts across many sections)

Orders are **negotiated**, not checked out. This shapes the schema, API, and screens:

- A consumer can order **custom items** the shop doesn't list. They are represented by a nullable `item_id` plus `custom_name`/`custom_unit` in `cart_items`, and `is_custom` + snapshot `name`/`unit` with nullable `unit_price` in `order_items`.
- Flow: `REQUESTED → UNDER_REVIEW → FINALIZED → AGREED → PREPARING → READY_FOR_PICKUP | OUT_FOR_DELIVERY → COMPLETED`. `FINALIZED → UNDER_REVIEW` on request change / owner reopen; `OUT_FOR_DELIVERY ⇄ DELIVERY_FAILED` for retries; `CANCELLED` is reachable from every non-terminal state (after AGREED only with a reason; REQUESTED and FINALIZED also auto-cancel by timeout via `orders.expires_at`).
- Two counters on `orders` give optimistic concurrency: `version` bumps on any line change and must match on finalize; `revision` bumps on each finalize and must match on agree. Mismatch ⇒ 409. Each finalize writes an insert-only snapshot: the bill header in `order_revisions` plus one row per line in `order_revision_items` (substitution links point within the same revision); `agreed_revision` names the bill the consumer accepted.
- Invariants the implementation must enforce server-side in a single `OrderStateMachine` service:
  - Finalize requires every custom line priced or unavailable and `subtotal ≥ min_order_amount`.
  - Consumers edit lines only in REQUESTED / UNDER_REVIEW; owners only in UNDER_REVIEW; lines are locked after AGREED.
  - Tracked stock decrements on AGREED and is restored on later cancel; COMPLETED requires `payment_status = paid`.
  - Every transition writes `order_status_history` (`changed_by` null = system) and emits a notification.
- Fulfilment status lives only in `orders.status`; `deliveries` holds details (rider, attempts, proof), not status.
- Orders snapshot mutable data (delivery address as jsonb, item name/unit/price on lines), and items are soft-deleted (`deleted_at`) so old orders stay valid.
- Roles are a set in `user_roles` (everyone is a consumer; creating a shop adds owner). OTPs are Redis-only, no table.
- One order = one shop; one cart per (consumer, shop), deleted when the order is placed. v1 is cash on delivery / pay at pickup.

## Planned verification (from `draft.md` §7)

When code exists, the expected test layers are: unit tests for every allowed and forbidden `OrderStateMachine` transition (including stale version/revision, revision line snapshots, unpaid completion, stock restore); timeout-job tests; API tests for OTP, search radius, and carts with custom items; and Playwright E2E for the happy path plus request-change, cancel, delivery-failed-retry and pickup no-show paths. See `draft.md` §7 for the full list and seed data.
