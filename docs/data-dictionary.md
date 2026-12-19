# Data dictionary and contracts

All timestamps use ISO 8601. `event_ts` is source business time; `ingested_at` is landing time. That distinction makes late-arriving records measurable and allows business-date reporting without confusing it with pipeline freshness.

## Event contract

| Field | Type | Required | Meaning |
| --- | --- | --- | --- |
| `event_id` | string | yes | Stable source event key; uniqueness and replay key |
| `order_id` | string | yes | Business order key |
| `event_ts` | timestamp | yes | Time the source event occurred |
| `ingested_at` | timestamp | yes | Time the landing adapter received the event |
| `op` | string | yes | Source operation, e.g. INSERT or UPDATE |
| `customer_id` | string | yes | Pseudonymous customer key |
| `product_id` | string | yes | Product key |
| `channel` | enum | yes | web, mobile, store, marketplace |
| `quantity` | positive integer | yes | Units on the order event |
| `unit_price` | positive decimal | yes | Unit price in demo USD |
| `status` | enum | yes | PLACED, PAID, SHIPPED, DELIVERED, CANCELLED |
| `source` | string | yes | Source system label |

## Layer contracts

- `bronze_events`: one immutable row per unique `event_id`, including invalid source events for audit.
- `silver_orders`: latest valid state per `order_id`; latest `event_ts` wins. Ties preserve the first accepted event. `net_sales = quantity * unit_price`.
- `quarantine_events`: one rejected event per `event_id`, with a stable reason code and original payload.
- `gold_daily_sales`: one row per `business_date, channel`; cancelled orders are excluded from revenue and order counts.
- `gold_product_sales`: one row per product; cancelled orders are excluded.
- `run_ledger`: one row per attempt with raw lines, newly observed events, duplicate count, accepted count, rejects, duration, and status.

## Quality checks

1. Required event fields are non-empty.
2. Quantity and unit price are greater than zero.
3. Event time parses as ISO 8601.
4. Channel and status values are from the declared enumerations.
5. Duplicate `event_id` values cannot create a second bronze event or silver order.
6. Gold is rebuilt transactionally from the accepted silver state after each run.
