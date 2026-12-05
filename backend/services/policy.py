# -*- coding: utf-8 -*-
"""联读门闩 · 咖啡烘焙曲线台 · 工艺策略（状态词表 + 定档轨裁决）。"""
from __future__ import annotations
from typing import Any

from db import connect

ALLOWED = {
    'green_bean': ['失败', '已完成', '已封', '已签发', '待上架', '待入', '待压', '待开', '待成', '待捻', '待校', '待测', '待记', '待走', '未判', '未检', '未测', '未清', '未满', '未稳', '未记', '未评', '未齐', '正式', '草稿', '试凝', '试拆', '试焙', '试煮', '试配', '进行中', '降温中'],
    'roast_batch': ['失败', '已完成', '已封', '已签发', '待上架', '待入', '待压', '待开', '待成', '待捻', '待校', '待测', '待记', '待走', '未判', '未检', '未测', '未清', '未满', '未稳', '未记', '未评', '未齐', '正式', '草稿', '试凝', '试拆', '试焙', '试煮', '试配', '进行中', '降温中'],
    'roast_curve': ['失败', '已完成', '已封', '已签发', '待上架', '待入', '待压', '待开', '待成', '待捻', '待校', '待测', '待记', '待走', '未判', '未检', '未测', '未清', '未满', '未稳', '未记', '未评', '未齐', '正式', '草稿', '试凝', '试拆', '试焙', '试煮', '试配', '进行中', '降温中'],
    'first_crack': ['失败', '已完成', '已封', '已签发', '待上架', '待入', '待压', '待开', '待成', '待捻', '待校', '待测', '待记', '待走', '未判', '未检', '未测', '未清', '未满', '未稳', '未记', '未评', '未齐', '正式', '草稿', '试凝', '试拆', '试焙', '试煮', '试配', '进行中', '降温中'],
    'bean_cool': ['失败', '已完成', '已封', '已签发', '待上架', '待入', '待压', '待开', '待成', '待捻', '待校', '待测', '待记', '待走', '未判', '未检', '未测', '未清', '未满', '未稳', '未记', '未评', '未齐', '正式', '草稿', '试凝', '试拆', '试焙', '试煮', '试配', '进行中', '降温中'],
    'cup_color': ['失败', '已完成', '已封', '已签发', '待上架', '待入', '待压', '待开', '待成', '待捻', '待校', '待测', '待记', '待走', '未判', '未检', '未测', '未清', '未满', '未稳', '未记', '未评', '未齐', '正式', '草稿', '试凝', '试拆', '试焙', '试煮', '试配', '进行中', '降温中'],
    'moisture_recheck': ['失败', '已完成', '已封', '已签发', '待上架', '待入', '待压', '待开', '待成', '待捻', '待校', '待测', '待记', '待走', '未判', '未检', '未测', '未清', '未满', '未稳', '未记', '未评', '未齐', '正式', '草稿', '试凝', '试拆', '试焙', '试煮', '试配', '进行中', '降温中'],
    'pack_seal': ['失败', '已完成', '已封', '已签发', '待上架', '待入', '待压', '待开', '待成', '待捻', '待校', '待测', '待记', '待走', '未判', '未检', '未测', '未清', '未满', '未稳', '未记', '未评', '未齐', '正式', '草稿', '试凝', '试拆', '试焙', '试煮', '试配', '进行中', '降温中'],
}


def validate_status(table: str, status: str) -> None:
    allowed = ALLOWED.get(table)
    if allowed is None:
        return
    if status not in allowed:
        raise ValueError(f"状态不允许: {status}")


def transition_note(table: str, old: str, new: str) -> str:
    return f"{table} {old} -> {new}"


# ---------------------------------------------------------------------------
# CR-F14 定档回退 · 工艺策略（policy 写口）
# 铁律：圣多美正式档禁止回试焙。正式 = 定格轨，零改写；回改只许在「可降集合」内，
# 而可降集合取 roast_batch 合法态全集并明确剔除「正式」（正式外）。
# ---------------------------------------------------------------------------
OFFICIAL_STATUS = "正式"
TRIAL_STATUS = "试焙"
REVERT_CODE_LOCKED = "OFFICIAL_TRACK_LOCKED"
REVERT_CODE_ALLOWED = "REVERT_ALLOWED"

# 试做/草稿轨族：这些态之间的回改属于试焙轨内部调整
TRIAL_TRACK_STATUSES: tuple[str, ...] = (
    "试焙", "草稿", "试煮", "试凝", "试拆", "试配",
)

# 回改「试焙」的可降集合：合法状态全集 − 正式档
REVERT_TO_TRIAL_ALLOWED_FROM = frozenset(ALLOWED["roast_batch"]) - {OFFICIAL_STATUS}


def official_revert_reason(batch_no: str | None, old_status: str = OFFICIAL_STATUS,
                            target: str = TRIAL_STATUS) -> str:
    """统一拒因文案：绑定批号与正式徽章，供烘焙详情条/前端 flash 原样展示。"""
    ref = batch_no or "该烘焙批"
    return (
        f"烘焙批「{ref}」已定格「{old_status}」档并钉正式徽章；"
        f"本闸只收正式烘焙、禁止回改「{target}」：回改可降集合不含「{OFFICIAL_STATUS}」，"
        f"定档轨单轨锁定，本次回改当场拒回刷，主册保持「{OFFICIAL_STATUS}」。"
    )


def is_official_status(status: Any) -> bool:
    return str(status or "") == OFFICIAL_STATUS


def revert_decision(row: dict[str, Any] | None = None,
                     target: str = TRIAL_STATUS) -> dict[str, Any]:
    """工艺策略对一次「回改试焙」请求的纯裁决（不写库、不加锁）。"""
    row = row or {}
    old = str(row.get("status") or "")
    batch_no = str(row.get("batch_no") or "")
    target = str(target or TRIAL_STATUS)

    if target != TRIAL_STATUS:
        return {
            "allowed": True,
            "code": "NON_REVERT_TRANSITION",
            "reason": "",
            "batch_no": batch_no,
            "from_status": old,
            "to_status": target,
            "track": "other",
            "badge": old or target,
            "can_revert_trial": True,
            "light_ok": True,
            "tone": "ok",
        }

    locked = old == OFFICIAL_STATUS or old not in REVERT_TO_TRIAL_ALLOWED_FROM
    if locked:
        return {
            "allowed": False,
            "code": REVERT_CODE_LOCKED,
            "reason": official_revert_reason(batch_no, old or OFFICIAL_STATUS, target),
            "batch_no": batch_no,
            "from_status": old,
            "to_status": target,
            "track": "official",
            "badge": OFFICIAL_STATUS,
            "can_revert_trial": False,
            "light_ok": False,
            "tone": "bad",
        }

    track = "trial" if old in TRIAL_TRACK_STATUSES else "in_process"
    return {
        "allowed": True,
        "code": REVERT_CODE_ALLOWED,
        "reason": "",
        "batch_no": batch_no,
        "from_status": old,
        "to_status": target,
        "track": track,
        "badge": old,
        "can_revert_trial": True,
        "light_ok": True,
        "tone": "ok",
    }


def batch_track_view(row: dict[str, Any] | None = None) -> dict[str, Any]:
    """工艺策略详情：把一行烘焙批翻译成「徽章 + 轨 + 回改许可灯」视图。

    前端烘焙列表与 /api/policy 详情必须逐字对得上：正式批 badge=正式、
    灯非绿、can_revert_trial=False。
    """
    row = row or {}
    status = str(row.get("status") or "")
    decision = revert_decision(row, TRIAL_STATUS)
    if status == OFFICIAL_STATUS:
        return {
            "id": row.get("id"),
            "batch_no": str(row.get("batch_no") or ""),
            "status": status,
            "track": "official",
            "track_label": "正式定档轨（旧轨只读封存）",
            "badge": OFFICIAL_STATUS,
            "badge_kind": "seal",
            "can_revert_trial": False,
            "light_ok": False,
            "tone": "bad",
            "light_label": "正式徽章已钉 · 禁止回试",
            "reject_reason": decision["reason"],
            "decision_code": decision["code"],
        }
    if status in TRIAL_TRACK_STATUSES:
        track, label, tone, light_label = "trial", "试焙轨（现行）", "ok", "试焙轨内调整"
    else:
        track, label, tone, light_label = "in_process", "在制轨", "warn", "在制态 · 可回改试焙"
    return {
        "id": row.get("id"),
        "batch_no": str(row.get("batch_no") or ""),
        "status": status,
        "track": track,
        "track_label": label,
        "badge": status or "未态",
        "badge_kind": "trial" if track == "trial" else "process",
        "can_revert_trial": status in REVERT_TO_TRIAL_ALLOWED_FROM,
        "light_ok": True,
        "tone": tone,
        "light_label": light_label,
        "reject_reason": "",
        "decision_code": decision["code"],
    }


def assert_batch_transition_allowed(table: str, old_status: str, new_status: str,
                                    batch_no: str = "") -> None:
    """供写口调用的策略硬校验：正式 → 试焙 直接抛 ValueError（HTTP 层映射 400）。"""
    if table != "roast_batch":
        return
    if str(new_status) == TRIAL_STATUS:
        decision = revert_decision(
            {"status": old_status, "batch_no": batch_no}, TRIAL_STATUS
        )
        if not decision["allowed"]:
            raise ValueError(decision["reason"])


def track_lock_bundle() -> dict[str, Any]:
    return {
        "gate": "CR-F14-定档回退",
        "rule_zh": "圣多美正式档禁止回试焙；正式档零改写；同窗回改只许单轨",
        "official_status": OFFICIAL_STATUS,
        "trial_status": TRIAL_STATUS,
        "official_track": [OFFICIAL_STATUS],
        "trial_track_statuses": list(TRIAL_TRACK_STATUSES),
        "revert_allowed_from": sorted(REVERT_TO_TRIAL_ALLOWED_FROM),
        "revert_forbidden_from": [OFFICIAL_STATUS],
        "single_track": True,
        "reject_code": REVERT_CODE_LOCKED,
    }


def _batch_views() -> list[dict[str, Any]]:
    try:
        with connect() as conn:
            rows = conn.execute("SELECT * FROM roast_batch ORDER BY id").fetchall()
        return [batch_track_view(dict(r)) for r in rows]
    except Exception:
        return []


def policy_bundle() -> dict:
    return {
        "product": 'cc-coffroast-lab',
        "title": '咖啡烘焙曲线台',
        "chain": '生豆入仓 → 烘焙批 → 温升曲线 → 一爆标记 → 出豆冷却 → 色泽杯测 → 含水复测 → 出厂封袋',
        "forbid": '渥堆/F0/扣留匣/放行证/轧染/切向/波美',
        "tables": list(ALLOWED.keys()),
        "track_lock": track_lock_bundle(),
        "batch_views": _batch_views(),
    }
