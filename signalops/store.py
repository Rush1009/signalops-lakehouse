"""SQLite persistence adapter for the local SignalOps demo."""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path


def data_dir() -> Path:
    path = Path(os.environ.get("SIGNALOPS_DATA_DIR", Path(__file__).resolve().parents[1] / "data"))
    (path / "raw").mkdir(parents=True, exist_ok=True)
    return path


def db_path() -> Path:
    return data_dir() / "signalops.db"


def raw_path() -> Path:
    return data_dir() / "raw" / "orders.jsonl"


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(db_path(), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def initialize() -> None:
    with connect() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS bronze_events (
          event_id TEXT PRIMARY KEY, order_id TEXT NOT NULL, event_ts TEXT NOT NULL,
          ingested_at TEXT NOT NULL, op TEXT NOT NULL, customer_id TEXT NOT NULL,
          product_id TEXT NOT NULL, channel TEXT NOT NULL, quantity INTEGER,
          unit_price REAL, status TEXT NOT NULL, source TEXT NOT NULL, payload TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS silver_orders (
          order_id TEXT PRIMARY KEY, event_id TEXT NOT NULL, event_ts TEXT NOT NULL,
          business_date TEXT NOT NULL, customer_id TEXT NOT NULL, product_id TEXT NOT NULL,
          channel TEXT NOT NULL, quantity INTEGER NOT NULL, unit_price REAL NOT NULL,
          net_sales REAL NOT NULL, status TEXT NOT NULL, source TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS quarantine_events (
          event_id TEXT PRIMARY KEY, order_id TEXT NOT NULL, reason TEXT NOT NULL,
          quarantined_at TEXT NOT NULL, payload TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS gold_daily_sales (
          business_date TEXT NOT NULL, channel TEXT NOT NULL, order_count INTEGER NOT NULL,
          units INTEGER NOT NULL, net_sales REAL NOT NULL,
          PRIMARY KEY (business_date, channel)
        );
        CREATE TABLE IF NOT EXISTS gold_product_sales (
          product_id TEXT PRIMARY KEY, order_count INTEGER NOT NULL,
          units INTEGER NOT NULL, net_sales REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS run_ledger (
          run_id INTEGER PRIMARY KEY AUTOINCREMENT, started_at TEXT NOT NULL,
          completed_at TEXT NOT NULL, run_type TEXT NOT NULL, raw_lines INTEGER NOT NULL,
          new_events INTEGER NOT NULL, duplicates INTEGER NOT NULL, accepted INTEGER NOT NULL,
          quarantined INTEGER NOT NULL, orders_upserted INTEGER NOT NULL,
          duration_ms INTEGER NOT NULL, status TEXT NOT NULL, message TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS ix_bronze_event_ts ON bronze_events(event_ts);
        CREATE INDEX IF NOT EXISTS ix_silver_business_date ON silver_orders(business_date);
        """)


def scalar(query: str, params: tuple = ()):
    with connect() as conn:
        row = conn.execute(query, params).fetchone()
    return row[0] if row else None
