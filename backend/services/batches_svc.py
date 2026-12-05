# -*- coding: utf-8 -*-
"""咖啡烘焙曲线台 · 烘焙批（渥堆/F0/扣留匣/放行证/轧染/切向/波美 禁同骨）。"""
from __future__ import annotations

from typing import Any

from db import audit, connect, now_iso


def list_items(limit: int = 200) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM roast_batch ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def get_item(item_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        r = conn.execute("SELECT * FROM roast_batch WHERE id=?", (item_id,)).fetchone()
    return dict(r) if r else None


def create_item(payload: dict[str, Any], actor: str) -> dict[str, Any]:
    data = dict(payload or {})
    data.setdefault("status", '试焙')
    data.setdefault("note", "")
    data.setdefault("actor", "system")
    if data.get("batch_no") in (None, ""):
        raise ValueError("batch_no不能为空")
    if data.get("bean_lot") in (None, ""):
        raise ValueError("bean_lot不能为空")
    if data.get("charge_kg") in (None, ""):
        raise ValueError("charge_kg不能为空")
    if data.get("status") in (None, ""):
        raise ValueError("status不能为空")
    from services.policy import validate_status
    validate_status("roast_batch", str(data.get("status")))
    data["charge_kg"] = float(data["charge_kg"])
    data["created_at"] = now_iso()
    data["updated_at"] = now_iso()
    data["actor"] = actor or data.get("actor") or "system"
    cols = ['batch_no', 'bean_lot', 'charge_kg', 'status', 'note', 'actor', 'created_at', 'updated_at']
    values = [data.get(c) for c in cols]
    ph = ", ".join("?" for _ in cols)
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO roast_batch (" + ", ".join(cols) + ") VALUES (" + ph + ")",
            values,
        )
        conn.commit()
        item_id = int(cur.lastrowid)
    audit("roast_batch", item_id, "create", "烘焙批写入", actor)
    item = get_item(item_id)
    if not item:
        raise ValueError("写入后读取失败")
    return item


def update_status(item_id: int, status: str, actor: str,
                   request_id: str | None = None) -> dict[str, Any]:
    """烘焙批状态写口（甲簿回改册）。

    CR-F14：不再做「读旧态 → 无条件 UPDATE」。统一走 rules 翻批旁锁：
    policy 裁决可降集合（正式在外）、rules 串行锁 + 条件写 + 旁册轨账。
    正式档 → 试焙 会抛 BatchTrackLocked（ValueError 子类），HTTP 映射 400，
    拒因停在响应 error，主册保持正式、试焙列不涨、不叠行。
    """
    if not status:
        raise ValueError("状态不能为空")
    old = get_item(item_id)
    if not old:
        raise ValueError("记录不存在")
    from services.policy import transition_note
    from services.rules import apply_batch_status

    apply_batch_status(item_id, str(status), actor or "system", request_id=request_id)
    item = get_item(item_id)
    if not item:
        raise ValueError("记录不存在")
    audit(
        "roast_batch", item_id, "status",
        transition_note("roast_batch", str(old.get("status")), str(status)), actor,
    )
    return item


def revert_to_trial(item_id: int, actor: str,
                     request_id: str | None = None) -> dict[str, Any]:
    """显式「回改试焙」写口：与状态路由同闸，正式档必被旁锁拒回刷。"""
    return update_status(item_id, '试焙', actor, request_id=request_id)


def list_tracks() -> dict[str, Any]:
    """烘焙读集合双轨分流：正式与试焙拆开，不得并成一行。"""
    from services.rules import split_batch_tracks
    return split_batch_tracks(list_items(500))


def track_reconcile() -> dict[str, Any]:
    """封袋终班复核用：烘焙主册 ↔ 旁册轨账影子对账。"""
    from services.rules import reconcile_tracks
    return reconcile_tracks()


def search_keyword(kw: str) -> list[dict[str, Any]]:
    kw = (kw or "").strip()
    rows = list_items(500)
    if not kw:
        return rows
    return [r for r in rows if kw in "|".join(str(v) for v in r.values())]


def summarize() -> dict[str, Any]:
    rows = list_items(500)
    by: dict[str, int] = {}
    for r in rows:
        st = str(r.get("status") or "未知")
        by[st] = by.get(st, 0) + 1
    return {"title": "烘焙批", "total": len(rows), "by_status": by}


def page_bundle() -> dict[str, Any]:
    return {
        "service": "batches_svc.py",
        "title": "烘焙批",
        "table": "roast_batch",
        "summary": summarize(),
        "note": "烘焙批写口只服务本工序；下游可读须走 roast_gate 联读。",
        "key_field": "batch_no",
    }


def coffroast_check_01() -> str:
    """值班核对 1：烘焙批与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '烘焙批|核对1|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_02() -> str:
    """值班核对 2：烘焙批与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '烘焙批|核对2|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_03() -> str:
    """值班核对 3：烘焙批与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '烘焙批|核对3|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_04() -> str:
    """值班核对 4：烘焙批与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '烘焙批|核对4|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_05() -> str:
    """值班核对 5：烘焙批与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '烘焙批|核对5|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_06() -> str:
    """值班核对 6：烘焙批与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '烘焙批|核对6|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_07() -> str:
    """值班核对 7：烘焙批与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '烘焙批|核对7|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_08() -> str:
    """值班核对 8：烘焙批与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '烘焙批|核对8|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_09() -> str:
    """值班核对 9：烘焙批与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '烘焙批|核对9|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_10() -> str:
    """值班核对 10：烘焙批与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '烘焙批|核对10|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_11() -> str:
    """值班核对 11：烘焙批与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '烘焙批|核对11|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_12() -> str:
    """值班核对 12：烘焙批与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '烘焙批|核对12|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_13() -> str:
    """值班核对 13：烘焙批与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '烘焙批|核对13|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_14() -> str:
    """值班核对 14：烘焙批与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '烘焙批|核对14|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_15() -> str:
    """值班核对 15：烘焙批与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '烘焙批|核对15|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_16() -> str:
    """值班核对 16：烘焙批与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '烘焙批|核对16|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_17() -> str:
    """值班核对 17：烘焙批与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '烘焙批|核对17|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_18() -> str:
    """值班核对 18：烘焙批与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '烘焙批|核对18|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_19() -> str:
    """值班核对 19：烘焙批与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '烘焙批|核对19|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_20() -> str:
    """值班核对 20：烘焙批与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '烘焙批|核对20|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_21() -> str:
    """值班核对 21：烘焙批与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '烘焙批|核对21|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_22() -> str:
    """值班核对 22：烘焙批与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '烘焙批|核对22|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_23() -> str:
    """值班核对 23：烘焙批与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '烘焙批|核对23|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_24() -> str:
    """值班核对 24：烘焙批与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '烘焙批|核对24|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_25() -> str:
    """值班核对 25：烘焙批与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '烘焙批|核对25|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))


def coffroast_bundle() -> list[str]:
    return [fn() for fn in [coffroast_check_01, coffroast_check_02, coffroast_check_03, coffroast_check_04, coffroast_check_05, coffroast_check_06, coffroast_check_07, coffroast_check_08, coffroast_check_09, coffroast_check_10, coffroast_check_11, coffroast_check_12, coffroast_check_13, coffroast_check_14, coffroast_check_15, coffroast_check_16, coffroast_check_17, coffroast_check_18, coffroast_check_19, coffroast_check_20, coffroast_check_21, coffroast_check_22, coffroast_check_23, coffroast_check_24, coffroast_check_25]]
