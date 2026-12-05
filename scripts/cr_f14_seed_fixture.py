#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CR-F14 夹具播种：把熟豆质检线 CR-圣多美-16 的定格正式档主链写入 COFFROAST_DATA。

用法：
  COFFROAST_DATA=/tmp/cr_f14_data python3 scripts/cr_f14_seed_fixture.py
幂等：按各业务键存在即跳过；库表由 seed_data() -> ensure_db() 自动建（含旁册轨账表）。
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

os.environ.setdefault("COFFROAST_DATA", "/tmp/cr_f14_data")

from db import connect, now_iso  # noqa: E402
from seed import seed_data  # noqa: E402

KEY = "CR-圣多美-16"
ACTOR = "cr-f14-seed"

# (表, 业务键列, 业务键值, 列->值)
CHAIN = [
    ("green_bean", "bean_lot", KEY, {
        "bean_lot": KEY, "origin": "圣多美 São Tomé", "kg": 60.0,
        "status": "正式", "note": "CR-F14 生豆入仓盯线批号（五页巡检末页）", "actor": ACTOR,
    }),
    ("roast_batch", "batch_no", KEY, {
        "batch_no": KEY, "bean_lot": KEY, "charge_kg": 12.0,
        "status": "正式",
        "note": "CR-F14 值守日志：烘焙批已定格正式档；工艺台回改试焙本闸必拒",
        "actor": ACTOR,
    }),
    ("roast_curve", "curve_no", "CURV-CR16", {
        "curve_no": "CURV-CR16", "batch_no": KEY, "ramp_c": 196.5,
        "status": "正式", "note": "温升曲线定格 · CR-圣多美-16", "actor": ACTOR,
    }),
    ("first_crack", "crack_no", "CRAC-CR16", {
        "crack_no": "CRAC-CR16", "batch_no": KEY, "crack_c": 196.8,
        "status": "正式", "note": "一爆标记定格 · CR-圣多美-16", "actor": ACTOR,
    }),
    ("bean_cool", "cool_no", "COOL-CR16", {
        "cool_no": "COOL-CR16", "batch_no": KEY, "exit_c": 32.0,
        "status": "正式", "note": "出豆冷却定格 · CR-圣多美-16", "actor": ACTOR,
    }),
    ("cup_color", "cup_no", "CUP-CR16", {
        "cup_no": "CUP-CR16", "batch_no": KEY, "agtron": 62.5,
        "status": "正式", "note": "色泽杯测定格 · CR-圣多美-16", "actor": ACTOR,
    }),
    ("moisture_recheck", "moist_no", "MOIS-CR16", {
        "moist_no": "MOIS-CR16", "batch_no": KEY, "pct": 10.8,
        "status": "正式", "note": "含水复测定格 · CR-圣多美-16", "actor": ACTOR,
    }),
    ("pack_seal", "pack_no", "PACK-CR16", {
        "pack_no": "PACK-CR16", "batch_no": KEY, "bag_code": "BAG-CR-圣多美-16",
        "status": "正式", "note": "出厂封袋账实 · CR-圣多美-16（封袋册邻切口）", "actor": ACTOR,
    }),
]


def upsert(conn, table: str, key_col: str, key_val: str, values: dict) -> tuple[int, bool]:
    exists = conn.execute(
        f"SELECT id FROM {table} WHERE {key_col}=?", (key_val,)
    ).fetchone()
    if exists:
        return int(exists["id"]), False
    cols = list(values.keys()) + ["created_at", "updated_at"]
    row = dict(values)
    ts = now_iso()
    row["created_at"] = ts
    row["updated_at"] = ts
    ph = ", ".join("?" for _ in cols)
    cur = conn.execute(
        f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({ph})",
        [row[c] for c in cols],
    )
    return int(cur.lastrowid), True


def main() -> int:
    seed_data()  # users + schema + 基线种子
    report = {"data": os.environ["COFFROAST_DATA"], "key": KEY, "rows": []}
    with connect() as conn:
        for table, key_col, key_val, values in CHAIN:
            rid, created = upsert(conn, table, key_col, key_val, values)
            report["rows"].append({
                "table": table, "key_col": key_col, "key": key_val,
                "id": rid, "created": created, "status": values.get("status"),
            })
        conn.commit()
        batch = conn.execute(
            "SELECT id, batch_no, status FROM roast_batch WHERE batch_no=?", (KEY,)
        ).fetchone()
        report["batch"] = dict(batch) if batch else None
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not report["batch"] or report["batch"]["status"] != "正式":
        print("FATAL: CR-圣多美-16 正式夹具未就位", file=sys.stderr)
        return 1
    print(f"OK: CR-F14 夹具就位：{KEY} 为正式档（id={report['batch']['id']}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
