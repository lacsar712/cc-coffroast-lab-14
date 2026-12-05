# -*- coding: utf-8 -*-
"""CR-F14 失败测乙 · policy 工艺策略 + roast_gate 烘焙齐套灯。

红相（修复前的假绿）：
  - policy 只有一张全站状态词表，正式/试焙并列 ALLOWED，没有定档轨策略，
    工艺条无法对「正式徽章」给出可回改裁决；
  - 齐套灯/联读只看各表「有无记录」，会把 CR-圣多美-16 这种正式批
    涂成绿色「可继续/可回试」，烘焙列表与工艺策略详情对不上徽章。

绿相（本文件验收）：
  - policy_bundle 带 track_lock：official_status=正式，revert_allowed_from（可降集合）
    明确不含「正式」；
  - batch_track_view(CR-圣多美-16)：track=official、badge=正式、
    can_revert_trial=False、light_ok=False（灯不得绿），拒因可读；
  - roast_gate.snapshot 的 track_lights 中该批为 bad/非绿，且与 /api/batches
    列表状态逐字一致（烘焙列表 ↔ 工艺详情核对）。
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

BATCH_NO = "CR-圣多美-16"
ACTOR = "yi-policy-checker"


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
            "note": "CR-F14 工艺策略核对对象：正式徽章",
        },
        ACTOR,
    )
    return batches_svc, row


def test_b1_policy_track_lock_reads_downgradable_set_excluding_official(
    official_cr_batch,
):
    from services.policy import (
        OFFICIAL_STATUS,
        policy_bundle,
        batch_track_view,
        revert_decision,
    )

    _svc, row = official_cr_batch
    bundle = policy_bundle()
    lock = bundle.get("track_lock")
    assert lock is not None, "policy_bundle 必须下发定档轨策略 track_lock"
    assert lock["official_status"] == "正式"
    assert lock["trial_status"] == "试焙"
    allowed = set(lock["revert_allowed_from"])
    assert OFFICIAL_STATUS == "正式"
    assert "正式" not in allowed, "可降集合必须把正式档排除在外（正式外）"
    assert "试焙" in allowed or "试焙" in lock.get("trial_track_statuses", [])

    view = batch_track_view(row)
    assert view["batch_no"] == BATCH_NO
    assert view["status"] == "正式"
    assert view["track"] == "official"
    assert view["badge"] == "正式", "工艺策略详情必须对出正式徽章"
    assert view["can_revert_trial"] is False
    assert view["light_ok"] is False, "正式批的回改许可灯不得为绿"
    assert view["tone"] in {"bad", "red", "locked"}
    assert BATCH_NO in view.get("reject_reason", "")

    decision = revert_decision(row, "试焙")
    assert decision["allowed"] is False
    assert decision.get("code") == "OFFICIAL_TRACK_LOCKED"
    assert "正式" in decision["reason"] and "试焙" in decision["reason"]


def test_b2_gate_track_light_is_red_and_matches_batches_list(official_cr_batch):
    svc, row = official_cr_batch
    from services import roast_gate
    from services.policy import policy_bundle

    snap = roast_gate.snapshot(BATCH_NO)
    lights = snap.get("track_lights")
    assert isinstance(lights, list) and lights, "联读快照必须带烘焙定档轨灯组"
    mine = [l for l in lights if l.get("ref") == BATCH_NO or l.get("batch_no") == BATCH_NO]
    assert len(mine) == 1, f"CR-圣多美-16 必须只有一盏轨灯，实际 {lights}"
    light = mine[0]
    assert light["badge"] == "正式"
    assert light["can_revert_trial"] is False
    assert light["ok"] is False, "齐套灯误把正式涂成可回试绿：ok 必须为 False"
    assert light.get("tone") in {"bad", "red", "locked"}

    # 看板接口同样可用（基线 test_gate_board 依赖 rules_bundle，曾因 hint NameError 全挂）
    board = roast_gate.board()
    assert board.get("title")
    assert "triage" in board

    # 烘焙列表 ↔ 工艺策略详情：同一批号的状态/徽章逐字一致，不得一边正式一边可回试
    bundle = policy_bundle()
    views = {v["batch_no"]: v for v in bundle.get("batch_views", [])}
    listed = {r["batch_no"]: r for r in svc.list_items(500)}
    assert BATCH_NO in views and BATCH_NO in listed
    assert listed[BATCH_NO]["status"] == views[BATCH_NO]["badge"] == "正式"
    assert views[BATCH_NO]["can_revert_trial"] is False

    # 快照 readiness 中必须有定档回退检查项且不为绿
    track_checks = snap.get("readiness", {}).get("track_checks", [])
    tc = [c for c in track_checks if BATCH_NO in str(c.get("ref", ""))]
    assert tc and tc[0]["ok"] is False
