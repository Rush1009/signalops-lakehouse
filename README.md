<p align="center">
  <img src="docs/hero.svg" alt="SignalOps Lakehouse: replay-safe pipelines, visible quality gates, trusted business data" width="100%">
</p>

<p align="center">
  <a href="https://github.com/Rush1009/signalops-lakehouse/actions/workflows/ci.yml"><img alt="CI" src="https://img.shields.io/github/actions/workflow/status/Rush1009/signalops-lakehouse/ci.yml?branch=main&label=CI&style=for-the-badge"></a>
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white">
  <img alt="Azure architecture" src="https://img.shields.io/badge/Azure-ready-0078D4?style=for-the-badge&logo=microsoftazure&logoColor=white">
  <img alt="License MIT" src="https://img.shields.io/badge/license-MIT-50d6be?style=for-the-badge">
</p>

<h1 align="center">SignalOps Lakehouse</h1>
<p align="center"><strong>A replay-safe commerce data platform with operational observability.</strong></p>

<p align="center">Ingest → Validate → Replay → Observe</p>

## Why this project

**A replay-safe commerce data platform with operational observability.**

SignalOps models the work a senior data engineer owns after a pipeline first succeeds: late and duplicated events, evolving order state, quarantined records, replay, service-level visibility, and trustworthy business outputs.

This portfolio demo runs locally with generated data. Its production architecture maps the same contracts to Azure Data Factory, ADLS Gen2, Azure Databricks, Delta Lake, and Unity Catalog.

> **Portfolio demo:** local storage is SQLite and local landing is JSONL. The Azure mapping below is a production design reference; this repository does not claim a live Azure deployment.

## Start the live demo

Requirements: Python 3.10+.

```powershell
cd SignalOps-Lakehouse
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
streamlit run app.py
```

Open the local URL shown by Streamlit. Select **Run a new batch** to generate and process the first event batch. The page shows pipeline health, data quality, order trends, and a run history. Use **Replay existing events** to reprocess the append-only source and see idempotency in action.

Run the pipeline without the dashboard:

```powershell
python -m signalops.pipeline --generate 800
python -m signalops.pipeline --replay
```

Or start the containerized demo:

```powershell
docker compose up --build
```

The app opens at `http://localhost:8501`. All commerce data is synthetic.

## GitHub pipelines

- **CI** runs on pushes and pull requests to `main`: installs app dependencies, compiles the Python modules, and builds the Docker image.
- **Container release** runs for version tags such as `v1.0.0`, then publishes the image to GitHub Container Registry (`ghcr.io/<owner>/signalops-lakehouse`).

To create a release after the repository is on GitHub:

```bash
git tag v1.0.0
git push origin v1.0.0
```

The publish workflow uses the repository's `GITHUB_TOKEN`; no personal token is stored in the project.

## What it demonstrates

- **Event ingestion:** append-only JSON Lines source with deterministic synthetic orders, duplicate deliveries, late arrivals, status changes, and deliberately invalid records.
- **Bronze:** immutable event identity and source metadata; duplicates are recognized on `event_id`.
- **Silver:** validated, deduplicated latest order state; invalid records are recorded in quarantine with a reason.
- **Gold:** daily commerce KPIs and product performance views.
- **Replay safety:** rerunning the same source does not multiply accepted events or current orders.
- **Operational controls:** run ledger, freshness, throughput, reject rate, and quality checks.
- **Governance-ready contracts:** explicit schemas, data dictionary, and source-to-target lineage.

## Architecture

```mermaid
flowchart LR
    A[Web / Store / Marketplace events] --> B[Append-only JSONL simulator]
    B --> C[Bronze: event ledger]
    C --> D{Quality gates}
    D -->|valid| E[Silver: latest order state]
    D -->|invalid| F[Quarantine: reason + payload]
    E --> G[Gold: daily and product marts]
    C --> H[Run ledger + freshness + metrics]
    E --> I[SignalOps live dashboard]
    F --> I
    G --> I
    H --> I
```

### Local-to-Azure mapping

| Demo component | Azure production counterpart |
| --- | --- |
| Event generator / JSONL landing | Source APIs or event hub landing into ADLS Gen2 |
| Python orchestration | Azure Data Factory trigger and Databricks job |
| SQLite bronze / silver / gold | Delta Lake tables in ADLS Gen2 |
| Schema and checks in `pipeline.py` | PySpark transformations and Delta constraints |
| Local quarantine table | ADLS quarantine path with governed access |
| `run_ledger` and dashboard | Azure Monitor / Log Analytics plus a Power BI or Streamlit operations view |
| Local environment | Unity Catalog permissions, managed identity, Key Vault, private networking |

The mapping is an implementation guide, not a claim that this demo is deployed to Azure.

## Data model and contracts

See [`docs/data-dictionary.md`](docs/data-dictionary.md) for fields and table grain, and [`docs/operations.md`](docs/operations.md) for replay, recovery, and SLA assumptions.

| Layer | Table | Grain |
| --- | --- | --- |
| Bronze | `bronze_events` | One row per unique source event ID |
| Silver | `silver_orders` | Latest accepted state per order ID |
| Quarantine | `quarantine_events` | One row per rejected event ID |
| Gold | `gold_daily_sales` | One row per business date and channel |
| Gold | `gold_product_sales` | One row per product |
| Ops | `run_ledger` | One row per processing attempt |

## Demo storyline

1. Start the dashboard and run an initial batch.
2. Point out the accepted, duplicate, and quarantined counts. The synthetic generator intentionally creates varied cases so the control plane is visible without external data.
3. Run a second batch and show how new events update the marts.
4. Replay the source. Source-event and order counts remain stable for already-seen event IDs; the run ledger records the replay.
5. Explain the cloud mapping: replace the local landing and storage adapters with ADLS and Delta, then schedule the job in ADF/Databricks while preserving the contracts and quality gates.

## Repository map

```text
app.py                       Streamlit operations dashboard
signalops/pipeline.py        Generator, validation, transforms, and CLI
signalops/store.py           SQLite schema and data access
.github/workflows/            CI and container release pipelines
docs/hero.svg                 Repository banner
docs/                        Architecture, contracts, and operations guide
Dockerfile                   Reproducible local container
docker-compose.yml           One-command demo
```

All displayed commerce data is synthetic. No credentials or cloud access are needed for the local demo.

## License

MIT; see [`LICENSE`](LICENSE).
