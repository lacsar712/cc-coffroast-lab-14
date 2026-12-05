# -*- coding: utf-8 -*-
"""咖啡烘焙曲线台 · 行业规则册 + CR-F14 翻批旁锁（定档回退单轨闩）。

三层职责：
1. 八个工序的规则入口/阻断文案（修复基线 hint 模板里未定义 title 的 NameError）；
2. 烘焙批「正式 → 试焙」回改的翻批旁锁：同批线程串行 + 事务内重读 + 条件 UPDATE，
   正式档回改当场拒回刷，并在 batch_track_ledger 旁册留下绑「正式印」的 reject 注解；
3. 读集合双轨分流（正式 / 试焙 拆开，同一批号不得并成一行）与主册↔旁册影子对账。
"""
from __future__ import annotations

import threading
from typing import Any

from db import audit, connect, now_iso
from services.policy import OFFICIAL_STATUS, TRIAL_STATUS, TRIAL_TRACK_STATUSES

CHAIN = '生豆入仓 → 烘焙批 → 温升曲线 → 一爆标记 → 出豆冷却 → 色泽杯测 → 含水复测 → 出厂封袋'
FORBID = '渥堆/F0/扣留匣/放行证/轧染/切向/波美'
PRODUCT = 'cc-coffroast-lab'


class BatchTrackLocked(ValueError):
    """翻批旁锁拒绝：正式档回改试焙，或同窗轨态竞争。属 ValueError → HTTP 400。"""

    def __init__(self, reason: str, decision: dict[str, Any] | None = None):
        super().__init__(reason)
        self.decision = decision or {}


# ---------------------------------------------------------------------------
# 工序规则册（基线切口，hint 渲染真实态）
# ---------------------------------------------------------------------------
def rule_beans_entry(row: dict[str, Any] | None = None) -> dict[str, Any]:
    """生豆入仓入口规则：状态与邻工序对照。"""
    row = row or {}
    title = '生豆入仓'
    status = str(row.get("status") or '草稿')
    return {
        "step": 1,
        "slug": 'beans',
        "title": title,
        "table": 'green_bean',
        "status": status,
        "default_status": '草稿',
        "hint": f"{title}当前态={status}；主链={CHAIN}",
    }

def rule_beans_blockers(row: dict[str, Any] | None = None) -> list[str]:
    """生豆入仓阻断文案（基线占位，出题时钉死真门闩）。"""
    info = rule_beans_entry(row)
    out = []
    if info["status"] in {"草稿", "试焙", "试煮", "试凝", "试拆", "试配"}:
        out.append("生豆入仓仍为试/草稿档，下游正式写口应拒")
    if info["status"] in {"失败"}:
        out.append("生豆入仓失败档禁止签发类写口")
    return out

def rule_batches_entry(row: dict[str, Any] | None = None) -> dict[str, Any]:
    """烘焙批入口规则：状态与邻工序对照。"""
    row = row or {}
    title = '烘焙批'
    status = str(row.get("status") or '试焙')
    return {
        "step": 2,
        "slug": 'batches',
        "title": title,
        "table": 'roast_batch',
        "status": status,
        "default_status": '试焙',
        "hint": f"{title}当前态={status}；主链={CHAIN}",
    }

def rule_batches_blockers(row: dict[str, Any] | None = None) -> list[str]:
    """烘焙批阻断文案：CR-F14 起钉死正式档回试焙旁锁。"""
    info = rule_batches_entry(row)
    out = []
    if info["status"] == OFFICIAL_STATUS:
        out.append("烘焙批已定格「正式」档并钉正式印：正式档禁止回改试焙，翻批旁锁单轨拒入")
    if info["status"] in {"草稿", "试焙", "试煮", "试凝", "试拆", "试配"}:
        out.append("烘焙批仍为试/草稿档，下游正式写口应拒")
    if info["status"] in {"失败"}:
        out.append("烘焙批失败档禁止签发类写口")
    return out

def rule_curves_entry(row: dict[str, Any] | None = None) -> dict[str, Any]:
    """温升曲线入口规则：状态与邻工序对照。"""
    row = row or {}
    title = '温升曲线'
    status = str(row.get("status") or '待开')
    return {
        "step": 3,
        "slug": 'curves',
        "title": title,
        "table": 'roast_curve',
        "status": status,
        "default_status": '待开',
        "hint": f"{title}当前态={status}；主链={CHAIN}",
    }

def rule_curves_blockers(row: dict[str, Any] | None = None) -> list[str]:
    """温升曲线阻断文案（基线占位，出题时钉死真门闩）。"""
    info = rule_curves_entry(row)
    out = []
    if info["status"] in {"草稿", "试焙", "试煮", "试凝", "试拆", "试配"}:
        out.append("温升曲线仍为试/草稿档，下游正式写口应拒")
    if info["status"] in {"失败"}:
        out.append("温升曲线失败档禁止签发类写口")
    return out

def rule_cracks_entry(row: dict[str, Any] | None = None) -> dict[str, Any]:
    """一爆标记入口规则：状态与邻工序对照。"""
    row = row or {}
    title = '一爆标记'
    status = str(row.get("status") or '未记')
    return {
        "step": 4,
        "slug": 'cracks',
        "title": title,
        "table": 'first_crack',
        "status": status,
        "default_status": '未记',
        "hint": f"{title}当前态={status}；主链={CHAIN}",
    }

def rule_cracks_blockers(row: dict[str, Any] | None = None) -> list[str]:
    """一爆标记阻断文案（基线占位，出题时钉死真门闩）。"""
    info = rule_cracks_entry(row)
    out = []
    if info["status"] in {"草稿", "试焙", "试煮", "试凝", "试拆", "试配"}:
        out.append("一爆标记仍为试/草稿档，下游正式写口应拒")
    if info["status"] in {"失败"}:
        out.append("一爆标记失败档禁止签发类写口")
    return out

def rule_cools_entry(row: dict[str, Any] | None = None) -> dict[str, Any]:
    """出豆冷却入口规则：状态与邻工序对照。"""
    row = row or {}
    title = '出豆冷却'
    status = str(row.get("status") or '降温中')
    return {
        "step": 5,
        "slug": 'cools',
        "title": title,
        "table": 'bean_cool',
        "status": status,
        "default_status": '降温中',
        "hint": f"{title}当前态={status}；主链={CHAIN}",
    }

def rule_cools_blockers(row: dict[str, Any] | None = None) -> list[str]:
    """出豆冷却阻断文案（基线占位，出题时钉死真门闩）。"""
    info = rule_cools_entry(row)
    out = []
    if info["status"] in {"草稿", "试焙", "试煮", "试凝", "试拆", "试配"}:
        out.append("出豆冷却仍为试/草稿档，下游正式写口应拒")
    if info["status"] in {"失败"}:
        out.append("出豆冷却失败档禁止签发类写口")
    return out

def rule_cups_entry(row: dict[str, Any] | None = None) -> dict[str, Any]:
    """色泽杯测入口规则：状态与邻工序对照。"""
    row = row or {}
    title = '色泽杯测'
    status = str(row.get("status") or '待测')
    return {
        "step": 6,
        "slug": 'cups',
        "title": title,
        "table": 'cup_color',
        "status": status,
        "default_status": '待测',
        "hint": f"{title}当前态={status}；主链={CHAIN}",
    }

def rule_cups_blockers(row: dict[str, Any] | None = None) -> list[str]:
    """色泽杯测阻断文案（基线占位，出题时钉死真门闩）。"""
    info = rule_cups_entry(row)
    out = []
    if info["status"] in {"草稿", "试焙", "试煮", "试凝", "试拆", "试配"}:
        out.append("色泽杯测仍为试/草稿档，下游正式写口应拒")
    if info["status"] in {"失败"}:
        out.append("色泽杯测失败档禁止签发类写口")
    return out

def rule_moistures_entry(row: dict[str, Any] | None = None) -> dict[str, Any]:
    """含水复测入口规则：状态与邻工序对照。"""
    row = row or {}
    title = '含水复测'
    status = str(row.get("status") or '未测')
    return {
        "step": 7,
        "slug": 'moistures',
        "title": title,
        "table": 'moisture_recheck',
        "status": status,
        "default_status": '未测',
        "hint": f"{title}当前态={status}；主链={CHAIN}",
    }

def rule_moistures_blockers(row: dict[str, Any] | None = None) -> list[str]:
    """含水复测阻断文案（基线占位，出题时钉死真门闩）。"""
    info = rule_moistures_entry(row)
    out = []
    if info["status"] in {"草稿", "试焙", "试煮", "试凝", "试拆", "试配"}:
        out.append("含水复测仍为试/草稿档，下游正式写口应拒")
    if info["status"] in {"失败"}:
        out.append("含水复测失败档禁止签发类写口")
    return out

def rule_packs_entry(row: dict[str, Any] | None = None) -> dict[str, Any]:
    """出厂封袋入口规则：状态与邻工序对照。"""
    row = row or {}
    title = '出厂封袋'
    status = str(row.get("status") or '草稿')
    return {
        "step": 8,
        "slug": 'packs',
        "title": title,
        "table": 'pack_seal',
        "status": status,
        "default_status": '草稿',
        "hint": f"{title}当前态={status}；主链={CHAIN}",
    }

def rule_packs_blockers(row: dict[str, Any] | None = None) -> list[str]:
    """出厂封袋阻断文案（基线占位，出题时钉死真门闩）。"""
    info = rule_packs_entry(row)
    out = []
    if info["status"] in {"草稿", "试焙", "试煮", "试凝", "试拆", "试配"}:
        out.append("出厂封袋仍为试/草稿档，下游正式写口应拒")
    if info["status"] in {"失败"}:
        out.append("出厂封袋失败档禁止签发类写口")
    return out

def all_rule_entries() -> list[dict[str, Any]]:
    return [
        rule_beans_entry(),
        rule_batches_entry(),
        rule_curves_entry(),
        rule_cracks_entry(),
        rule_cools_entry(),
        rule_cups_entry(),
        rule_moistures_entry(),
        rule_packs_entry(),
    ]

def rules_bundle() -> dict[str, Any]:
    return {
        "product": PRODUCT,
        "chain": CHAIN,
        "forbid": FORBID,
        "entries": all_rule_entries(),
    }


# ---------------------------------------------------------------------------
# CR-F14 翻批旁锁：同批单轨串行 + 条件写 + 旁册轨账 + 双轨分流/对账
# ---------------------------------------------------------------------------
_BATCH_LOCKS: dict[int, threading.RLock] = {}
_BATCH_LOCKS_GUARD = threading.Lock()


def batch_flip_lock(item_id: int) -> threading.RLock:
    """同一烘焙批的翻写串行闩（进程内同窗单轨；SQL 条件写兜底跨进程抢改）。"""
    key = int(item_id)
    with _BATCH_LOCKS_GUARD:
        lk = _BATCH_LOCKS.get(key)
        if lk is None:
            lk = threading.RLock()
            _BATCH_LOCKS[key] = lk
        return lk


def official_seal(batch_no: str | None) -> str:
    """回改注解绑定的旁层正式印。"""
    return f"正式印·{batch_no or '#'}"


def _append_track_event(conn, *, batch_no: str, item_id: int, track_from: str,
                        track_to: str, decision: str, reason: str, actor: str,
                        request_id: str | None, seal: str) -> int:
    cur = conn.execute(
        """INSERT INTO batch_track_ledger
           (batch_no, item_id, track_from, track_to, decision, seal, reason,
            request_id, actor, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (batch_no, item_id, track_from, track_to, decision, seal, reason,
         request_id, actor or "system", now_iso()),
    )
    return int(cur.lastrowid)


def _record_reject(*, batch_no: str, item_id: int, old_status: str, new_status: str,
                   reason: str, actor: str, request_id: str | None, seal: str) -> None:
    """拒入也跨表双写：旁册轨账一条 reject 注解 + audit_log 一条拒回刷流水。"""
    with connect() as conn:
        _append_track_event(
            conn, batch_no=batch_no, item_id=item_id, track_from=old_status,
            track_to=new_status, decision="reject", reason=reason, actor=actor,
            request_id=request_id, seal=seal,
        )
        conn.commit()
    audit("roast_batch", item_id, "revert-reject", reason, actor or "system")


def apply_batch_status(item_id: int, new_status: str, actor: str,
                       request_id: str | None = None) -> dict[str, Any]:
    """烘焙批状态翻写的加锁入口（rules 翻批旁锁）。

    成功返回 policy 裁决；正式→试焙 抛 BatchTrackLocked（ValueError 子类），
    且主册 roast_batch 零改写、旁册已留绑正式印的 reject 注解。
    """
    from services.policy import revert_decision, validate_status

    if not new_status:
        raise ValueError("状态不能为空")
    validate_status("roast_batch", new_status)

    lock = batch_flip_lock(item_id)
    with lock:
        conn = connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT * FROM roast_batch WHERE id=?", (item_id,)
            ).fetchone()
            if row is None:
                conn.rollback()
                raise ValueError("记录不存在")
            old = dict(row)
            old_status = str(old.get("status") or "")
            batch_no = str(old.get("batch_no") or "")
            decision = revert_decision(old, str(new_status))

            if not decision["allowed"]:
                conn.rollback()
                reason = str(decision["reason"])
                _record_reject(
                    batch_no=batch_no, item_id=int(item_id), old_status=old_status,
                    new_status=str(new_status), reason=reason, actor=actor or "system",
                    request_id=request_id, seal=official_seal(batch_no),
                )
                raise BatchTrackLocked(reason, decision)

            # 合法翻写：条件谓词钉住事务内读到的旧轨态，跨端抢改时 rowcount=0
            cur = conn.execute(
                "UPDATE roast_batch SET status=?, updated_at=? WHERE id=? AND status=?",
                (str(new_status), now_iso(), item_id, old_status),
            )
            if cur.rowcount != 1:
                conn.rollback()
                reason = (
                    "烘焙批轨态已被同一窗口的他端抢改，翻批旁锁按同窗单轨原则拒入本次回改；"
                    "请刷新烘焙列表并核对正式徽章后再操作。"
                )
                _record_reject(
                    batch_no=batch_no, item_id=int(item_id), old_status=old_status,
                    new_status=str(new_status), reason=reason, actor=actor or "system",
                    request_id=request_id, seal=official_seal(batch_no),
                )
                raise BatchTrackLocked(reason, {"code": "TRACK_RACE_LOCKED"})

            _append_track_event(
                conn, batch_no=batch_no, item_id=int(item_id),
                track_from=old_status, track_to=str(new_status), decision="accept",
                reason=f"roast_batch {old_status} -> {new_status}", actor=actor or "system",
                request_id=request_id, seal="",
            )
            conn.commit()
            return decision
        finally:
            conn.close()


def split_batch_tracks(rows: list[dict[str, Any]] | None) -> dict[str, Any]:
    """烘焙读集合双轨分流：正式桶与试焙桶拆开，同一批号只落在一个桶、不并成一行。"""
    official: list[dict[str, Any]] = []
    trial: list[dict[str, Any]] = []
    other: list[dict[str, Any]] = []
    for raw in rows or []:
        row = dict(raw) if not isinstance(raw, dict) else raw
        status = str(row.get("status") or "")
        if status == OFFICIAL_STATUS:
            official.append(row)
        elif status in TRIAL_TRACK_STATUSES:
            trial.append(row)
        else:
            other.append(row)
    return {
        "official": official,
        "trial": trial,
        "other": other,
        "counts": {
            "official": len(official),
            "trial": len(trial),
            "other": len(other),
            "total": len(rows or []),
        },
        "rule": "正式轨与试焙轨拆分读取；CR-圣多美-16 等正式批不得并入试焙行",
    }


def reconcile_tracks() -> dict[str, Any]:
    """影子对账：主册 roast_batch 与旁册 batch_track_ledger 跨表核对。

    - reject（正式→试焙）注解存在时，主册该批号必须仍是正式（拒入已生效）；
    - 不得存在 accept 的 正式→试焙 双写事件。
    """
    with connect() as conn:
        batches = [
            dict(r)
            for r in conn.execute(
                "SELECT id, batch_no, status FROM roast_batch ORDER BY id"
            ).fetchall()
        ]
        events = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM batch_track_ledger ORDER BY id"
            ).fetchall()
        ]
    status_by_no = {str(b.get("batch_no")): str(b.get("status") or "") for b in batches}
    mismatches: list[dict[str, Any]] = []
    official_locked: list[str] = []
    for e in events:
        bno = str(e.get("batch_no") or "")
        if e.get("decision") == "reject" and e.get("track_from") == OFFICIAL_STATUS \
                and e.get("track_to") == TRIAL_STATUS:
            current = status_by_no.get(bno)
            if current != OFFICIAL_STATUS:
                mismatches.append({
                    "batch_no": bno,
                    "issue": "旁册有正式→试焙拒入注解，但主册已离开正式轨",
                    "event_id": e.get("id"),
                    "current_status": current,
                })
            elif bno not in official_locked:
                official_locked.append(bno)
        if e.get("decision") == "accept" and e.get("track_from") == OFFICIAL_STATUS \
                and e.get("track_to") == TRIAL_STATUS:
            mismatches.append({
                "batch_no": bno,
                "issue": "出现 正式→试焙 accept 双写，违反定档轨单轨锁",
                "event_id": e.get("id"),
            })
    return {
        "ok": not mismatches,
        "mismatches": mismatches,
        "event_count": len(events),
        "official_locked": official_locked,
        "track_counts": split_batch_tracks(batches)["counts"],
    }
