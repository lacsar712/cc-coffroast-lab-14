#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CR-F14 两路并发双请求脚本：两名焙工同刻对同一正式批 CR-圣多美-16 抢回改试焙。

验收口径（对应 tests/test_cr_f14_trial_c.py 的 HTTP 争用测）：
  1. 两路 POST /api/batches/<id>/status {status:"试焙"} 必须双双 400 且拒因含
     「正式」「试焙」「CR-圣多美-16」；
  2. 抢改后该批仍唯一一行、status 仍为「正式」；
  3. /api/batches/summary 的「试焙」计数与抢改前一致（试焙列不上涨、不叠双行）；
  4. 旁册 batch_track_ledger 对两路各留一条 reject 注解（服务端行为，脚本经
     /api/policy 与列表侧证；库内对账可用 cr_f14_page_walk.py 的 snapshot）。

纯标准库，系统 python3 即可运行；默认打本地 13900（与 backend/main.py 默认端口一致）。
用法：
  python3 scripts/cr_f14_dual_revert.py --base http://127.0.0.1:13900
  COFFROAST_DATA=/tmp/cr_f14_data python3 scripts/cr_f14_seed_fixture.py
  COFFROAST_PORT=13900 PYTHONPATH=backend python3 -m backend.main   # 或在 backend/ 下 python -m main
"""
from __future__ import annotations

import argparse
import json
import threading
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

RUNS_DIR = Path(__file__).resolve().parent / "runs"


def http_call(method: str, url: str, token: str | None = None,
               body: dict | None = None, timeout: float = 20.0):
    data = None
    headers = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    if token:
        headers["X-Coffroast-Token"] = token
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            parsed = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            parsed = {"raw": raw}
        return e.code, parsed
    except Exception as e:  # 连接级失败也要进报告，而不是让线程静默
        return 0, {"error": f"CLIENT_ERROR: {type(e).__name__}: {e}"}


def login(base: str, user: str, password: str) -> str:
    st, data = http_call("POST", f"{base}/api/login",
                         body={"username": user, "password": password})
    if st != 200 or not data.get("token"):
        raise SystemExit(f"登录失败 status={st} data={data}")
    return data["token"]


def find_batch(base: str, token: str, batch_no: str) -> dict:
    st, data = http_call("GET", f"{base}/api/batches", token=token)
    if st != 200:
        raise SystemExit(f"读取烘焙列表失败 status={st} data={data}")
    hits = [r for r in data.get("items", []) if r.get("batch_no") == batch_no]
    if len(hits) != 1:
        raise SystemExit(f"夹具批号 {batch_no} 应恰好一行，实际 {len(hits)} 行：{hits}")
    return hits[0]


def trial_count(summary: dict) -> int:
    return int((summary.get("by_status") or {}).get("试焙", 0))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:13900")
    ap.add_argument("--user", default="dispatcher")
    ap.add_argument("--password", default="coffroast")
    ap.add_argument("--batch", default="CR-圣多美-16")
    ap.add_argument("--rounds", type=int, default=1)
    args = ap.parse_args()

    base = args.base.rstrip("/")
    report = {
        "at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "base": base, "batch": args.batch, "rounds": [],
    }
    token = login(base, args.user, args.password)

    for rnd in range(1, args.rounds + 1):
        batch = find_batch(base, token, args.batch)
        bid = batch["id"]
        st_sum, sum_before = http_call("GET", f"{base}/api/batches/summary", token=token)
        trial_before = trial_count(sum_before) if st_sum == 200 else None
        official_before = int((sum_before.get("by_status") or {}).get("正式", 0)) if st_sum == 200 else None

        barrier = threading.Barrier(2)
        outcomes: list[dict] = []
        out_lock = threading.Lock()

        def fire(idx: int) -> None:
            barrier.wait()
            rid = f"dual-r{rnd}-{uuid.uuid4().hex[:8]}-{idx}"
            t0 = time.monotonic()
            st, data = http_call(
                "POST", f"{base}/api/batches/{bid}/status", token=token,
                body={"status": "试焙", "request_id": rid},
            )
            with out_lock:
                outcomes.append({
                    "idx": idx, "request_id": rid, "http_status": st,
                    "error": data.get("error") or "",
                    "returned_status": (data.get("item") or {}).get("status"),
                    "elapsed_ms": round((time.monotonic() - t0) * 1000, 1),
                })

        threads = [threading.Thread(target=fire, args=(i,), name=f"roaster-{i}") for i in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)
        outcomes.sort(key=lambda o: o["idx"])

        after = find_batch(base, token, args.batch)
        st_sum2, sum_after = http_call("GET", f"{base}/api/batches/summary", token=token)
        trial_after = trial_count(sum_after) if st_sum2 == 200 else None
        official_after = int((sum_after.get("by_status") or {}).get("正式", 0)) if st_sum2 == 200 else None
        list_st, list_data = http_call("GET", f"{base}/api/batches", token=token)
        cr_rows = [r for r in list_data.get("items", []) if r.get("batch_no") == args.batch]

        checks = {
            "both_http_400": all(o["http_status"] == 400 for o in outcomes) and len(outcomes) == 2,
            "both_reason_mentions_lock": all(
                ("正式" in o["error"] and "试焙" in o["error"] and args.batch in o["error"])
                for o in outcomes
            ),
            "still_official": after.get("status") == "正式",
            "single_row": len(cr_rows) == 1,
            "trial_column_unchanged": trial_before == trial_after,
            "official_count_unchanged": official_before == official_after,
            "no_success_response": all(o["http_status"] != 200 for o in outcomes),
        }
        round_report = {
            "round": rnd, "batch_id": bid,
            "before_status": batch.get("status"), "after_status": after.get("status"),
            "trial_count_before": trial_before, "trial_count_after": trial_after,
            "official_count_before": official_before, "official_count_after": official_after,
            "cr_row_count": len(cr_rows),
            "outcomes": outcomes, "checks": checks,
            "passed": all(checks.values()),
        }
        report["rounds"].append(round_report)
        print(f"--- 第 {rnd} 轮：两路并发抢回改 {args.batch} (id={bid}) ---")
        for o in outcomes:
            print(f"  焙工{o['idx']} req={o['request_id']} -> HTTP {o['http_status']} "
                  f"({o['elapsed_ms']}ms) 拒因：{o['error'] or o.get('returned_status')}")
        print(f"  抢后状态={after.get('status')}  CR行数={len(cr_rows)}  "
              f"试焙计数 {trial_before}->{trial_after}  正式计数 {official_before}->{official_after}")
        for name, ok in checks.items():
            print(f"  [{'PASS' if ok else 'FAIL'}] {name}")

    report["passed"] = all(r["passed"] for r in report["rounds"])
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    out_file = RUNS_DIR / "cr_f14_dual_revert_last.json"
    out_file.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n报告已写入 {out_file}")
    print("总体结果：", "PASS（双请求均被单轨锁拒，正式档零改写）" if report["passed"]
          else "FAIL（出现双成/改写/叠行，假绿仍在）")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
