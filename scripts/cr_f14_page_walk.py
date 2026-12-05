#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CR-F14 五页依次巡检：烘焙批 → 温升曲线 → 色泽杯测 → 出豆冷却 → 生豆入仓，
全程盯 CR-圣多美-16，并做「烘焙列表 ↔ 工艺策略详情」徽章核对与齐套灯/对账校验。

纯标准库。用法：
  python3 scripts/cr_f14_page_walk.py --base http://127.0.0.1:13900
"""
from __future__ import annotations

import argparse
import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

RUNS_DIR = Path(__file__).resolve().parent / "runs"
KEY = "CR-圣多美-16"

PAGES = [
    ("/batches.html", "烘焙批", ["烘焙批", "回改试焙", "工艺策略详情"]),
    ("/curves.html", "温升曲线", ["温升曲线"]),
    ("/cups.html", "色泽杯测", ["色泽杯测"]),
    ("/cools.html", "出豆冷却", ["出豆冷却"]),
    ("/beans.html", "生豆入仓", ["生豆入仓"]),
]

API_CHECKS = [
    ("/api/batches", "batches", "batch_no", KEY, "roast_batch 正式档"),
    ("/api/curves", "curves", "batch_no", KEY, "温升曲线行"),
    ("/api/cups", "cups", "batch_no", KEY, "色泽杯测行"),
    ("/api/cools", "cools", "batch_no", KEY, "出豆冷却行"),
    ("/api/beans", "beans", "bean_lot", KEY, "生豆入仓行"),
]


def call(method: str, url: str, token: str | None = None):
    headers = {"Accept": "application/json"}
    if token:
        headers["X-Coffroast-Token"] = token
    req = urllib.request.Request(url, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode("utf-8")
            ctype = resp.headers.get("Content-Type", "")
            if "json" in ctype:
                return resp.status, json.loads(raw)
            return resp.status, raw
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(raw)
        except json.JSONDecodeError:
            return e.code, raw


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:13900")
    ap.add_argument("--user", default="dispatcher")
    ap.add_argument("--password", default="coffroast")
    args = ap.parse_args()
    base = args.base.rstrip("/")
    report = {"at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
              "base": base, "pages": [], "api": [], "cross": {}}
    failures = 0

    # 登录走 POST 带 body
    login_body = json.dumps({"username": args.user, "password": args.password}).encode()
    req = urllib.request.Request(
        f"{base}/api/login", data=login_body,
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            login = json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        print(f"FATAL 登录失败：{e}")
        return 2
    token = login.get("token")
    if not token:
        print(f"FATAL 登录无 token：{login}")
        return 2
    print(f"登录成功：{login.get('user', {}).get('username')} / {login.get('user', {}).get('role')}")

    print("\n== 五页依次巡检（HTML 可达性 + 关键文案/控件） ==")
    for path, name, markers in PAGES:
        st, html = call("GET", f"{base}{path}", token=token)
        ok = st == 200 and isinstance(html, str) and all(m in html for m in markers)
        missing = [m for m in markers if not (isinstance(html, str) and m in html)]
        report["pages"].append({"path": path, "name": name, "status": st,
                                "ok": ok, "missing_markers": missing})
        print(f"  [{'PASS' if ok else 'FAIL'}] GET {path} {name} status={st}"
              + (f" 缺标记={missing}" if missing else ""))
        failures += 0 if ok else 1

    print("\n== 五页对应 API 盯 CR-圣多美-16 ==")
    for path, slug, key_col, key_val, label in API_CHECKS:
        st, data = call("GET", f"{base}{path}", token=token)
        items = data.get("items", []) if isinstance(data, dict) else []
        hits = [r for r in items if str(r.get(key_col)) == key_val]
        official = [r for r in hits if r.get("status") == "正式"]
        ok = st == 200 and len(hits) >= 1 and (slug != "batches" or len(official) == 1)
        report["api"].append({"path": path, "label": label, "status": st,
                              "hits": len(hits), "official_hits": len(official), "ok": ok})
        extra = f"正式行={len(official)}" if slug == "batches" else f"状态={[r.get('status') for r in hits]}"
        print(f"  [{'PASS' if ok else 'FAIL'}] {path} {label}：命中 {len(hits)} 行（{extra}）")
        failures += 0 if ok else 1

    print("\n== 烘焙列表 ↔ 工艺策略详情 徽章核对 ==")
    st, policy = call("GET", f"{base}/api/policy", token=token)
    lock = (policy or {}).get("track_lock", {})
    views = {v.get("batch_no"): v for v in (policy or {}).get("batch_views", [])}
    view = views.get(KEY)
    stb, batches = call("GET", f"{base}/api/batches", token=token)
    listed = next((r for r in batches.get("items", []) if r.get("batch_no") == KEY), None)
    cross_checks = {
        "policy_200": st == 200,
        "track_lock_present": bool(lock),
        "official_excluded_from_allowed": "正式" not in (lock.get("revert_allowed_from") or []),
        "view_present": view is not None,
        "view_badge_official": bool(view and view.get("badge") == "正式"),
        "view_cannot_revert": bool(view and view.get("can_revert_trial") is False),
        "view_light_not_green": bool(view and view.get("light_ok") is False and view.get("tone") == "bad"),
        "list_status_official": bool(listed and listed.get("status") == "正式"),
        "badge_matches_list": bool(view and listed and view.get("badge") == listed.get("status") == "正式"),
    }
    report["cross"] = cross_checks
    for name, ok in cross_checks.items():
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
        failures += 0 if ok else 1

    print("\n== 齐套灯 / 影子对账（gate snapshot） ==")
    st, snap = call("GET", f"{base}/api/gate/snapshot?ref={urllib.parse.quote(KEY)}", token=token)
    lights = [l for l in (snap or {}).get("track_lights", []) if l.get("ref") == KEY]
    light_ok = len(lights) == 1 and lights[0].get("ok") is False and lights[0].get("tone") == "bad" \
        and lights[0].get("badge") == "正式" and lights[0].get("can_revert_trial") is False
    recon = (snap or {}).get("track_reconcile", {})
    recon_ok = bool(recon.get("ok")) and KEY in recon.get("official_locked", [])
    track_checks = [c for c in (snap or {}).get("readiness", {}).get("track_checks", [])
                    if KEY in str(c.get("ref", ""))]
    tc_ok = bool(track_checks) and track_checks[0].get("ok") is False and track_checks[0].get("tone") == "bad"
    for name, ok in [("gate_snapshot_200", st == 200), ("track_light_red", light_ok),
                    ("shadow_reconcile_ok", recon_ok), ("readiness_track_check_red", tc_ok)]:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
        failures += 0 if ok else 1
    report["gate"] = {"status": st, "light": lights[0] if lights else None,
                      "reconcile": recon, "track_check": track_checks[0] if track_checks else None,
                      "ok": light_ok and recon_ok and tc_ok and st == 200}

    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    out = RUNS_DIR / "cr_f14_page_walk_last.json"
    report["passed"] = failures == 0
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n报告已写入 {out}")
    print("五页巡检总体：", "PASS" if failures == 0 else f"FAIL（{failures} 项未过）")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
