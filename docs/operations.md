# Operations and recovery guide

## Freshness and service targets

The demo records source-event time and landing time separately. A production SLA should be agreed with consumers; a reasonable demonstration target is **gold marts refreshed within 15 minutes of landing** and **zero unreviewed critical quality failures**. Those are proposed targets, not measured service guarantees.

## Run types

- **Incremental:** append a generated source batch, then process the complete landed file. In production, replace the file scan with a checkpoint or source offset.
- **Replay:** reprocess landed events. Bronze's primary key on `event_id` makes repeated delivery idempotent; the run ledger still records the attempt.

## Failure handling

The local adapter uses a single SQLite transaction for bronze, quarantine, silver, and gold changes. A process failure before commit rolls back that processing transaction; the append-only JSONL source remains available for replay. In Azure, use Delta transactions and durable checkpoints with an ADF retry policy.

## Triage sequence

1. Check the latest `run_ledger` entry and duration.
2. Compare `raw_lines`, `new_events`, and `duplicates` to separate no-data, replay, and source-redelivery cases.
3. Inspect quarantine reason counts and representative payloads before changing a contract.
4. Correct the upstream issue or validation rule, then replay from the retained source.
5. Reconcile silver orders and gold totals to the source control totals before closing the incident.

## Production hardening backlog

- Replace local SQLite and JSONL adapters with ADLS Gen2 and Delta tables.
- Add event-time watermarking, schema registry/compatibility policy, and source offsets.
- Add SCD Type 2 customer/product dimensions and as-of joins where business history requires them.
- Move secrets to Key Vault; apply Unity Catalog grants and PII classification.
- Add alert routing, run correlation IDs, cost metrics, and freshness SLOs.
- Add CI quality checks, integration tests, and deployment promotion after environment-specific configuration is agreed.
