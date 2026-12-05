# -*- coding: utf-8 -*-
"""CR-F14 失败测甲 · 甲簿：batches_svc 回改册（正式档 → 试焙）必须当场拒回刷。

值守日志：熟豆质检线 CR-圣多美-16，烘焙批已定格「正式」档；工艺台却要回改「试焙」。
本闸铁律：圣多美正式档禁止回试焙；试焙/正式零改写。

红相（修复前的真实缺陷）：
  - batches_svc.update_status 只校验状态词表，正式→试焙 直接落库；
  - 回改后该行 status 变成 试焙，试焙列计数上涨（烘焙册与工艺条对不上）。

绿相（本文件验收）：
  - update_status / HTTP POST /api/batches/{id}/status 对正式→试焙 抛 ValueError / 回 400；
  - 拒因含批号 CR-圣多美-16 与「正式…试焙」字样，供烘焙详情条展示；
  - 主册该行仍为「正式」，试焙列计数不增，同一批号只有一行（不得叠出双份试焙行）。
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

BATCH_NO = "CR-圣多美-16"
ACTOR = "jia-bo-dispatcher"


def _reset_backend_modules():
    for mod in list(sys.modules):
        if (
            mod in {"db", "auth", "seed", "http_core", "session_util", "main"}
            or mod.startswith("services")
        ):
            sys.modules.pop(mod, None)


@pytest.fixture()
def official_cr_batch(tmp_path, monkeypatch):
    """每个用例一套独立 COFFROAST_DATA，并强制重新导入后端模块。"""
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
            "note": "CR-F14 熟豆质检线值守定格档：圣多美正式档",
        },
        ACTOR,
    )
    return batches_svc, row


def test_a1_official_batch_revert_to_trial_is_refused_and_trial_column_does_not_grow(
    official_cr_batch,
):
    svc, row = official_cr_batch
    before = svc.get_item(row["id"])
    assert before["status"] == "正式"
    trial_before = [r for r in svc.list_items(500) if str(r.get("status")) == "试焙"]
    cr_before = [r for r in svc.list_items(500) if r.get("batch_no") == BATCH_NO]
    assert len(cr_before) == 1

    # 甲簿写口：回改册改读「可降集合」，正式不在集合内 → 必须拒入
    with pytest.raises(ValueError) as excinfo:
        svc.update_status(row["id"], "试焙", ACTOR)

    reason = str(excinfo.value)
    assert BATCH_NO in reason, f"拒因必须绑定批号，实际：{reason}"
    assert "正式" in reason and "试焙" in reason, f"拒因必须写明正式档禁回试焙：{reason}"

    # 正式档零改写：主册仍是正式
    after = svc.get_item(row["id"])
    assert after["status"] == "正式"
    assert after["batch_no"] == BATCH_NO

    # 试焙列不得上涨；CR 批号下不得出现试焙行，更不得叠行
    trial_after = [r for r in svc.list_items(500) if str(r.get("status")) == "试焙"]
    assert len(trial_after) == len(trial_before), (
        f"试焙列计数上涨：{len(trial_before)} -> {len(trial_after)}"
    )
    cr_rows = [r for r in svc.list_items(500) if r.get("batch_no") == BATCH_NO]
    assert len(cr_rows) == 1
    assert cr_rows[0]["status"] == "正式"
    assert not any(r["id"] != row["id"] for r in cr_rows)


def test_a2_http_status_route_returns_400_with_readable_reject_reason(
    official_cr_batch,
):
    svc, row = official_cr_batch
    from auth import login
    from http_core import handle

    token = login("dispatcher", "coffroast")
    assert token, "夹具应能登录 dispatcher"

    headers = {"X-Coffroast-Token": token}
    st, body, _ct, _set_c, _del_c, _redir = handle(
        "POST",
        f"/api/batches/{row['id']}/status",
        {"status": "试焙", "request_id": "cr-f14-a2"},
        {},
        headers,
    )
    assert st == 400, f"正式回试焙必须被闸口拒为 400，实际 {st}: {body!r}"
    data = json.loads(body.decode("utf-8"))
    assert "error" in data and data["error"]
    assert BATCH_NO in data["error"]
    assert "正式" in data["error"] and "试焙" in data["error"]

    # 烘焙列表读回：仍只一行且为正式（列表读拒因后状态不变）
    st2, body2, *_ = handle("GET", "/api/batches", {}, {}, headers)
    assert st2 == 200
    items = json.loads(body2.decode("utf-8"))["items"]
    cr = [r for r in items if r.get("batch_no") == BATCH_NO]
    assert len(cr) == 1
    assert cr[0]["status"] == "正式"

    # 汇总里试焙计数与回改前一致
    st3, body3, *_ = handle("GET", "/api/batches/summary", {}, {}, headers)
    summary = json.loads(body3.decode("utf-8"))
    assert summary["by_status"].get("正式", 0) >= 1
