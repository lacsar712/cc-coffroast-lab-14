# -*- coding: utf-8 -*-
from __future__ import annotations
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DATA = Path(os.environ.get("COFFROAST_DATA") or "/data")
DB_PATH = DATA / "coffroast.sqlite3"


def data_dir() -> Path:
    """每次连接按当前环境变量解析数据目录（测试 monkeypatch 后可即时隔离）。"""
    return Path(os.environ.get("COFFROAST_DATA") or "/data")


def db_path() -> Path:
    return data_dir() / "coffroast.sqlite3"

SCHEMA = """
CREATE TABLE IF NOT EXISTS green_bean(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  bean_lot TEXT NOT NULL,
  origin TEXT NOT NULL,
  kg REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS roast_batch(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  batch_no TEXT NOT NULL,
  bean_lot TEXT NOT NULL,
  charge_kg REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS roast_curve(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  curve_no TEXT NOT NULL,
  batch_no TEXT NOT NULL,
  ramp_c REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS first_crack(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  crack_no TEXT NOT NULL,
  batch_no TEXT NOT NULL,
  crack_c REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS bean_cool(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  cool_no TEXT NOT NULL,
  batch_no TEXT NOT NULL,
  exit_c REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS cup_color(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  cup_no TEXT NOT NULL,
  batch_no TEXT NOT NULL,
  agtron REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS moisture_recheck(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  moist_no TEXT NOT NULL,
  batch_no TEXT NOT NULL,
  pct REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS pack_seal(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  pack_no TEXT NOT NULL,
  batch_no TEXT NOT NULL,
  bag_code TEXT NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT UNIQUE NOT NULL,
  password TEXT NOT NULL,
  role TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_log(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  table_name TEXT, row_id INTEGER, action TEXT, detail TEXT, actor TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS batch_track_ledger(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  batch_no TEXT NOT NULL,
  item_id INTEGER,
  track_from TEXT,
  track_to TEXT,
  decision TEXT NOT NULL,
  seal TEXT,
  reason TEXT,
  request_id TEXT,
  actor TEXT,
  created_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_batch_track_ledger_batch ON batch_track_ledger(batch_no, id);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    data = data_dir()
    data.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path(), timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=15000")
    return conn


def ensure_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)
        conn.commit()


def audit(table: str, row_id: int, action: str, detail: str, actor: str) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO audit_log(table_name, row_id, action, detail, actor, created_at) VALUES (?,?,?,?,?,?)",
            (table, row_id, action, detail, actor, now_iso()),
        )
        conn.commit()
