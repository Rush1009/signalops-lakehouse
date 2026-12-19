"""Generate, validate, and materialize replay-safe commerce events."""
from __future__ import annotations

import argparse
import json
import random
import time
import uuid
from datetime import datetime, timedelta, timezone

from . import store

CHANNELS = ("web", "mobile", "store", "marketplace")
STATUSES = ("PLACED", "PAID", "SHIPPED", "DELIVERED", "CANCELLED")
PRODUCTS = tuple(f"SKU-{n:03}" for n in range(1, 31))


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def generate_events(count: int = 800) -> list[dict]:
    """Create a self-contained demo batch with duplicates, late and bad events."""
    rng = random.Random(int(time.time() // 60) + count)
    now = utcnow()
    batch = uuid.uuid4().hex[:8]
    events = []
    for i in range(count):
        created = now - timedelta(minutes=rng.randint(0, 60 * 72))
        event = {
            "event_id": f"{batch}-{i:06}", "order_id": f"ORD-{batch}-{i:06}",
            "event_ts": created.isoformat(), "ingested_at": now.isoformat(),
            "op": "INSERT", "customer_id": f"CUS-{rng.randint(1, 420):04}",
            "product_id": rng.choice(PRODUCTS), "channel": rng.choice(CHANNELS),
            "quantity": rng.randint(1, 5), "unit_price": round(rng.uniform(8, 380), 2),
            "status": rng.choice(STATUSES), "source": rng.choice(CHANNELS),
        }
        if i % 47 == 0:
            event["quantity"] = -1
        elif i % 53 == 0:
            event["unit_price"] = 0
        events.append(event)
        if i % 29 == 0:
            events.append(event.copy())  # at-least-once delivery duplicate
    return events


def append_batch(count: int = 800) -> int:
    events = generate_events(count)
    path = store.raw_path()
    with path.open("a", encoding="utf-8") as stream:
        for event in events:
            stream.write(json.dumps(event, separators=(",", ":")) + "\n")
    return len(events)


def validation_reason(e: dict) -> str | None:
    required = ("event_id", "order_id", "event_ts", "customer_id", "product_id", "channel", "quantity", "unit_price", "status", "source")
    if any(e.get(k) in (None, "") for k in required):
        return "missing_required_field"
    try:
        if int(e["quantity"]) <= 0:
            return "quantity_must_be_positive"
        if float(e["unit_price"]) <= 0:
            return "unit_price_must_be_positive"
        datetime.fromisoformat(e["event_ts"].replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return "invalid_type_or_timestamp"
    if e["channel"] not in CHANNELS:
        return "unknown_channel"
    if e["status"] not in STATUSES:
        return "unknown_status"
    return None


def process(run_type: str = "incremental") -> dict:
    store.initialize()
    started = utcnow()
    tick = time.perf_counter()
    path = store.raw_path()
    events = []
    if path.exists():
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                try:
                    events.append(json.loads(line))
                except json.JSONDecodeError:
                    continue

    inserted = duplicates = accepted = quarantined = upserted = 0
    with store.connect() as conn:
        # Incremental runs skip already-landed event IDs so run-level duplicate
        # counts describe redelivery within the newly observed input. Replay
        # deliberately sends every source row through the idempotency gate.
        prior_ids = set()
        batch_ids = set()
        if run_type == "incremental":
            prior_ids = {row[0] for row in conn.execute("SELECT event_id FROM bronze_events")}
        for e in events:
            event_id = str(e.get("event_id", ""))
            if event_id in prior_ids:
                continue
            if run_type == "incremental" and event_id in batch_ids:
                duplicates += 1
                continue
            reason = validation_reason(e)
            payload = json.dumps(e, separators=(",", ":"), sort_keys=True)
            cur = conn.execute("""INSERT OR IGNORE INTO bronze_events
                (event_id,order_id,event_ts,ingested_at,op,customer_id,product_id,channel,quantity,unit_price,status,source,payload)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
                str(e.get("event_id", "")), str(e.get("order_id", "")), str(e.get("event_ts", "")),
                str(e.get("ingested_at", "")), str(e.get("op", "INSERT")), str(e.get("customer_id", "")),
                str(e.get("product_id", "")), str(e.get("channel", "")), e.get("quantity"), e.get("unit_price"),
                str(e.get("status", "")), str(e.get("source", "")), payload))
            if cur.rowcount == 0:
                duplicates += 1
                continue
            batch_ids.add(event_id)
            inserted += 1
            if reason:
                conn.execute("INSERT OR REPLACE INTO quarantine_events VALUES (?,?,?,?,?)",
                    (str(e.get("event_id", "")), str(e.get("order_id", "")), reason, utcnow().isoformat(), payload))
                quarantined += 1
                continue
            conn.execute("""INSERT INTO silver_orders VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(order_id) DO UPDATE SET event_id=excluded.event_id,event_ts=excluded.event_ts,
                business_date=excluded.business_date,customer_id=excluded.customer_id,product_id=excluded.product_id,
                channel=excluded.channel,quantity=excluded.quantity,unit_price=excluded.unit_price,
                net_sales=excluded.net_sales,status=excluded.status,source=excluded.source
                WHERE excluded.event_ts >= silver_orders.event_ts""", (
                e["order_id"], e["event_id"], e["event_ts"], e["event_ts"][:10], e["customer_id"],
                e["product_id"], e["channel"], int(e["quantity"]), float(e["unit_price"]),
                round(int(e["quantity"]) * float(e["unit_price"]), 2), e["status"], e["source"]))
            accepted += 1
            upserted += 1

        conn.execute("DELETE FROM gold_daily_sales")
        conn.execute("""INSERT INTO gold_daily_sales
            SELECT business_date, channel, COUNT(*), SUM(quantity), ROUND(SUM(net_sales),2)
            FROM silver_orders WHERE status <> 'CANCELLED' GROUP BY business_date, channel""")
        conn.execute("DELETE FROM gold_product_sales")
        conn.execute("""INSERT INTO gold_product_sales
            SELECT product_id, COUNT(*), SUM(quantity), ROUND(SUM(net_sales),2)
            FROM silver_orders WHERE status <> 'CANCELLED' GROUP BY product_id""")

    duration = int((time.perf_counter() - tick) * 1000)
    completed = utcnow()
    result = {"raw_lines": len(events), "new_events": inserted, "duplicates": duplicates,
              "accepted": accepted, "quarantined": quarantined, "orders_upserted": upserted,
              "duration_ms": duration}
    with store.connect() as conn:
        conn.execute("""INSERT INTO run_ledger
            (started_at,completed_at,run_type,raw_lines,new_events,duplicates,accepted,quarantined,orders_upserted,duration_ms,status,message)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""", (started.isoformat(), completed.isoformat(), run_type,
            len(events), inserted, duplicates, accepted, quarantined, upserted, duration, "SUCCESS", "Quality gates completed"))
    return result


def run_batch(count: int = 800) -> dict:
    appended = append_batch(count)
    result = process("incremental")
    result["appended_lines"] = appended
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generate", type=int, metavar="COUNT", help="append a synthetic event batch and process it")
    parser.add_argument("--replay", action="store_true", help="reprocess all landed events idempotently")
    args = parser.parse_args()
    store.initialize()
    if args.generate:
        result = run_batch(args.generate)
    elif args.replay:
        result = process("replay")
    else:
        parser.print_help()
        return
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
