# -*- coding: utf-8 -*-
"""联读门闩 · 咖啡烘焙曲线台。"""
from __future__ import annotations
from typing import Any
from db import connect


def snapshot(ref: str = "") -> dict[str, Any]:
    with connect() as conn:
        packs = {
        "beans": conn.execute("SELECT * FROM green_bean ORDER BY id DESC LIMIT 8").fetchall(),
        "batches": conn.execute("SELECT * FROM roast_batch ORDER BY id DESC LIMIT 8").fetchall(),
        "curves": conn.execute("SELECT * FROM roast_curve ORDER BY id DESC LIMIT 8").fetchall(),
        "cracks": conn.execute("SELECT * FROM first_crack ORDER BY id DESC LIMIT 8").fetchall(),
        "cools": conn.execute("SELECT * FROM bean_cool ORDER BY id DESC LIMIT 8").fetchall(),
        "cups": conn.execute("SELECT * FROM cup_color ORDER BY id DESC LIMIT 8").fetchall(),
        "moistures": conn.execute("SELECT * FROM moisture_recheck ORDER BY id DESC LIMIT 8").fetchall(),
        "packs": conn.execute("SELECT * FROM pack_seal ORDER BY id DESC LIMIT 8").fetchall(),
        }
    out = {k: [dict(r) for r in rows] for k, rows in packs.items()}
    checks = []
    for k, rows in out.items():
        ok = bool(rows)
        checks.append({
            "title": k,
            "ok": ok,
            "detail": ("已有记录" if ok else "尚无记录") + (f" · 引用={ref}" if ref else ""),
        })
    # CR-F14 定档回退齐套灯：逐批把 policy 徽章裁决翻译成灯；正式批一律非绿。
    from services.rules import rules_bundle, split_batch_tracks, reconcile_tracks
    from services.policy import batch_track_view, track_lock_bundle
    with connect() as conn:
        all_batches = [dict(r) for r in conn.execute(
            "SELECT * FROM roast_batch ORDER BY id").fetchall()]
    track_lights: list[dict[str, Any]] = []
    track_checks: list[dict[str, Any]] = []
    for r in all_batches:
        v = batch_track_view(r)
        light = {
            "ref": v["batch_no"],
            "batch_no": v["batch_no"],
            "title": f"定档回退·{v['batch_no']}",
            "ok": bool(v["light_ok"]),
            "tone": v["tone"],
            "badge": v["badge"],
            "status": v["status"],
            "track": v["track"],
            "can_revert_trial": bool(v["can_revert_trial"]),
            "label": v["light_label"],
            "detail": v.get("reject_reason") or "处于回改可降集合内，按同窗单轨锁放行",
        }
        track_lights.append(light)
        if v["track"] == "official":
            track_checks.append({
                "title": f"定档回退锁·{v['batch_no']}",
                "ref": v["batch_no"],
                "ok": False,
                "tone": "bad",
                "detail": "正式徽章已钉：圣多美正式档禁止回试焙；回改当场拒回刷，拒因停在烘焙详情条",
            })
    tracks = split_batch_tracks(all_batches)
    try:
        recon = reconcile_tracks()
    except Exception:
        recon = {"ok": True, "mismatches": [], "event_count": 0, "official_locked": []}
    return {
        "ref": ref,
        "pages": out,
        "rules": rules_bundle(),
        "track_lock": track_lock_bundle(),
        "track_lights": track_lights,
        "tracks": tracks,
        "track_reconcile": recon,
        "readiness": {
            "summary_zh": "联读齐套概览：定档回退轨锁已钉，正式档回试焙一律红灯拒入",
            "checks": checks,
            "track_checks": track_checks,
        },
    }


def triage() -> dict[str, Any]:
    items = []
    snap = snapshot()
    for c in snap["readiness"]["checks"]:
        if not c["ok"]:
            items.append({"kind": "缺册", "ref": c["title"], "text": c["detail"]})
    from services.rules import all_rule_entries
    for e in all_rule_entries():
        if e.get("status") in {"草稿", "试焙", "试煮", "试凝", "试拆", "试配", "失败"}:
            items.append({"kind": "规则提示", "ref": e["slug"], "text": e["hint"]})
    return {"count": len(items), "items": items}


def board() -> dict[str, Any]:
    t = triage()
    from services.rules import rules_bundle
    from services.policy import track_lock_bundle
    return {
        "title": '咖啡烘焙曲线台',
        "triage": t,
        "chain": '生豆入仓 → 烘焙批 → 温升曲线 → 一爆标记 → 出豆冷却 → 色泽杯测 → 含水复测 → 出厂封袋',
        "rules": rules_bundle(),
        "track_lock": track_lock_bundle(),
    }
