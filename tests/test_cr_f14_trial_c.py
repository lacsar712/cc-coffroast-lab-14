# -*- coding: utf-8 -*-
"""CR-F14 争用失败测 · rules 翻批旁锁（同一正式批两端同刻抢回改试焙）。

红相（修复前的争用缺陷）：
  - 两名焙工同刻对 CR-圣多美-16（正式）发回改试焙；
  - update_status 是「读旧态 → 无条件 UPDATE」，无单轨锁、无条件谓词，
    两端都成功（双成），正式档被改写成试焙，甚至叠出双份试焙行。

绿相（本文件验收）：
  - rules 翻批旁锁对同一批号同窗串行化 + 条件写 + 旁册注解；
  - 两路（服务层线程 / HTTP 双请求）全部被拒，无一双成；
  - 主册 CR-圣多美-16 仍唯一且为正式；试焙轨无 CR 行；
  - batch_track_ledger 旁册留下两条 reject 注解，均绑「正式印·CR-圣多美-16」，
    旧正式轨只读封存、现行轨仍钉正式（双轨分流但不并成一行）。
"""
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

BATCH_NO = "CR-圣多美-16"


def _reset_backend_modules():
    for mod in list(sys.modules):
        if (
            mod in {"db", "auth", "seed", "http_core", "session_util", "main"}
            or mod.startswith("services")
        ):
            sys.modules.pop(mod, None)


@pytest.fixture()
def official_cr_batch(tmp_path, monkeypatch):
    monkeypatch.setenv("COFFROAST_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("LAB_FRONTEND", str(ROOT / "frontend"))
    _reset_backend_modules()
    from seed import seed_data

    seed_data()
    from services import batches_svc

    row = batches_svc.create_item(
        {
            "batch_no": BATCH_NO,
            "bean_lot": "圣多美·CR16",
            "charge_kg": 12.0,
            "status": "正式",
            "note": "CR-F14 争用锁对象",
        },
        "c-lock-seeder",
    )
    return batches_svc, row


def _parallel_service_reverts(svc, item_id, workers=2):
    """两路线程在同一屏障上同时抢回改（服务层直连写口）。"""
    outcomes = []
    barrier = threading.Barrier(workers)
    lock = threading.Lock()

    def worker(idx: int):
        barrier.wait()
        try:
            item = svc.update_status(item_id, "试焙", f"roaster-{idx}")
            with lock:
                outcomes.append({"ok": True, "status": item.get("status"), "idx": idx})
        except Exception as exc:  # 拒入是本闸期望路径
            with lock:
                outcomes.append({"ok": False, "error": str(exc), "idx": idx})

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(workers)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    return sorted(outcomes, key=lambda o: o["idx"])


def test_c1_two_roasters_concurrent_revert_both_locked_single_track(official_cr_batch):
    svc, row = official_cr_batch
    trial_before = [r for r in svc.list_items(500) if str(r.get("status")) == "试焙"]

    outcomes = _parallel_service_reverts(svc, row["id"], workers=2)
    assert len(outcomes) == 2
    assert all(not o["ok"] for o in outcomes), f"争用下出现回改成功（双成）：{outcomes}"
    for o in outcomes:
        assert "正式" in o["error"] and "试焙" in o["error"]

    after = svc.get_item(row["id"])
    assert after["status"] == "正式", "争用后正式档被改写"

    all_rows = svc.list_items(500)
    cr_rows = [r for r in all_rows if r.get("batch_no") == BATCH_NO]
    assert len(cr_rows) == 1, "同批号必须只有一行，不得叠出双份试焙行"
    assert cr_rows[0]["status"] == "正式"
    trial_after = [r for r in all_rows if str(r.get("status")) == "试焙"]
    assert len(trial_after) == len(trial_before)

    # rules 翻批旁锁：轨账分流读——正式桶有 CR，试焙桶无 CR
    from services import rules

    tracks = rules.split_batch_tracks(all_rows)
    assert any(r["batch_no"] == BATCH_NO for r in tracks["official"])
    assert not any(r["batch_no"] == BATCH_NO for r in tracks["trial"])

    # 旁册（熟豆旁册/轨账）留两条 reject 注解，绑定旁层正式印
    from db import connect

    with connect() as conn:
        events = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM batch_track_ledger WHERE batch_no=? ORDER BY id",
                (BATCH_NO,),
            ).fetchall()
        ]
    rejects = [e for e in events if e["decision"] == "reject"]
    assert len(rejects) == 2, f"两路抢回都应留拒入注解，实际 {events}"
    for e in rejects:
        assert "正式" in str(e.get("seal") or ""), "回改注解必须绑旁层正式印"
        assert e["track_from"] == "正式" and e["track_to"] == "试焙"
        assert e["actor"] in {"roaster-0", "roaster-1"}

    # 影子对账：主册与旁册一致，无 mismatches
    recon = rules.reconcile_tracks()
    assert recon["ok"] is True, recon
    assert BATCH_NO in recon.get("official_locked", [])


def test_c2_two_concurrent_http_requests_both_rejected(official_cr_batch):
    svc, row = official_cr_batch
    from auth import login
    from http_core import handle

    token = login("dispatcher", "coffroast")
    assert token

    def one_request(idx: int):
        barrier.wait()
        st, body, *_ = handle(
            "POST",
            f"/api/batches/{row['id']}/status",
            {"status": "试焙", "request_id": f"cr-f14-c2-{idx}"},
            {},
            {"X-Coffroast-Token": token},
        )
        try:
            data = json.loads(body.decode("utf-8"))
        except Exception:
            data = {"raw": body.decode("utf-8", "ignore")}
        return idx, st, data

    barrier = threading.Barrier(2)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda i: one_request(i), range(2)))

    statuses = [st for _i, st, _d in results]
    assert statuses == [400, 400], f"两路并发回改必须双双 400，实际 {results}"
    for _i, _st, data in results:
        assert "正式" in data.get("error", "") and "试焙" in data.get("error", "")

    cr = [r for r in svc.list_items(500) if r.get("batch_no") == BATCH_NO]
    assert len(cr) == 1 and cr[0]["status"] == "正式"
