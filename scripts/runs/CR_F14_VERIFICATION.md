# CR-F14 封袋终班复核 · 定档回退闸 · 复核记录

值守线：**熟豆质检线 CR-圣多美-16**。事实：烘焙批已定格「正式」档，工艺台发起
「回改试焙」。本闸铁律：**圣多美正式档禁止回试焙；试焙/正式零改写；同窗回改只许单轨。**

## 1. 先红（禁止跳过复现）

三支测试先于任何产品修改写好并运行，6 个用例全部按缺陷红相失败，日志：
[`cr_f14_red_20261205.log`](cr_f14_red_20261205.log)

| 测试文件 | 模块写口 | 红相（修复前实测） |
| --- | --- | --- |
| `tests/test_cr_f14_trial_a.py` | `services/batches_svc.py`（甲簿回改册） | `DID NOT RAISE`：`update_status(正式→试焙)` 成功；HTTP `POST /api/batches/2/status` 返回 **200 且 status=试焙**，试焙列上涨 |
| `tests/test_cr_f14_trial_b.py` | `services/policy.py` + `services/roast_gate.py`（工艺策略/齐套灯） | `policy` 无 `OFFICIAL_STATUS/track_lock`；`roast_gate.snapshot` 被 `rules.py` 八个 hint 的 `NameError: title` 打挂，正式徽章/非绿灯契约缺失（假绿） |
| `tests/test_cr_f14_trial_c.py` | `services/rules.py`（翻批旁锁） | 两路线程并发抢回 **双成**（两条 `{'ok': True, 'status': '试焙'}`）；两路 HTTP 并发均 **200**，无单轨锁、无旁册 |

## 2. 分模块救绿（三处写口，禁止只改一处）

- **policy（工艺策略）**：新增定档轨模型。`REVERT_TO_TRIAL_ALLOWED_FROM = ALLOWED['roast_batch'] - {'正式'}`
  （可降集合、正式外）；`revert_decision()` / `batch_track_view()` 对正式批裁决
  `allowed=False, code=OFFICIAL_TRACK_LOCKED, badge=正式, can_revert_trial=False, light_ok=False, tone=bad`，
  拒因统一绑定批号；`policy_bundle()` 下发 `track_lock` 与每批 `batch_views`。
- **rules（翻批旁锁）**：修复全部入口 hint 的 `title` NameError；新增同批 `RLock` 串行闩、
  `BEGIN IMMEDIATE` 事务内重读、`status=旧态` 条件 UPDATE（跨进程抢改写 rowcount=0 拒入）；
  拒入在新表 `batch_track_ledger` 落 `decision=reject` 注解并绑 `正式印·<批号>`，同时写
  `audit_log(action='revert-reject')`（跨表双写）；成功落 `accept`。
  另提供 `split_batch_tracks()`（正式/试焙/其它拆开，同批号不并成一行）与 `reconcile_tracks()`（主册↔旁册影子对账）。
- **batches_svc（甲簿回改册）**：`update_status(..., request_id=None)` 统一改走
  `rules.apply_batch_status`；新增 `revert_to_trial()`、`list_tracks()`、`track_reconcile()`；
  `create_item` 补状态词校验。`http_core` 状态路由对 batches 透传 `request_id`
  （其它七工序签名不变，兼容）；`db.connect()` 按环境动态解析数据目录并加 `busy_timeout`，
  SCHEMA 增加 `batch_track_ledger`。
- **roast_gate（齐套灯）**：`snapshot()` 增加 `track_lights`（正式批 `ok=false/tone=bad`）、
  `readiness.track_checks`、`tracks` 双轨分流与 `track_reconcile`；`board()` 带 `track_lock`。
- **前端烘焙批页**：`frontend/batches.html` 增拒因详情条与「工艺策略详情·定档轨对徽章」卡；
  `js/pages/batches.js` 自定义表渲染正式徽章/策略灯/行内「回改试焙」按钮，拒绝时把完整拒因
  持久停在详情条并刷新列表证明仍正式；`js/common.js` 支持 `tone=bad` 红灯 chip 与转义；
  `css/coffroast.css` 增红灯/正式印/拒因条/核对清单样式。

## 3. 绿相

```bash
pytest tests/ -q            # 8 passed（含原有 test_main_chain / test_seed）
pytest tests/test_cr_f14_trial_a.py tests/test_cr_f14_trial_b.py tests/test_cr_f14_trial_c.py -q
# 连跑 3 轮均 6 passed，争用用例无抖动；从 /tmp 以绝对路径、无 PYTHONPATH 运行同样 8 passed
```

## 4. 真实服务 + 两路并发 + 五页巡检（已点脚本）

```bash
# 全新数据目录启动（boot 会幂等补位 CR-圣多美-16 全链正式夹具，无需先播种）
COFFROAST_DATA=/tmp/cr_f14_data COFFROAST_PORT=13900 \
  PYTHONPATH=backend LAB_FRONTEND=frontend \
  python -m main            # 在 backend/ 目录或设 PYTHONPATH 后运行

python3 scripts/cr_f14_dual_revert.py --base http://127.0.0.1:13900   # 两路并发双请求
python3 scripts/cr_f14_page_walk.py  --base http://127.0.0.1:13900   # 五页依次巡检
```

实测证据（本机 2026-12-05）：

- 并发脚本两轮（含首次手动播种库与全新 boot 库）均 **7/7 PASS**：两路 HTTP 400、拒因含
  `CR-圣多美-16/正式/试焙`、抢后仍唯一一行 `正式`、试焙计数 `1→1`、正式计数不变。
  日志：`cr_f14_dual_revert_live.log`、`cr_f14_dual_revert_freshboot.log`；
  结构化报告：`cr_f14_dual_revert_last.json`（`passed: true`）。
- 五页巡检（烘焙批→温升曲线→色泽杯测→出豆冷却→生豆入仓）**25/25 PASS**：五页 HTML 200 且含关键控件文案；
  五个 API 均命中 CR 行且 batches 行唯一正式；policy 徽章/灯与列表逐字一致；gate 轨灯红、
  影子对账 `ok=true` 且 `official_locked=['CR-圣多美-16']`。
  日志：`cr_f14_page_walk_freshboot.log`、`cr_f14_page_walk_live_after_dual.log`；
  报告：`cr_f14_page_walk_last.json`（`passed: true`）。
- 库内跨表双写实查：`batch_track_ledger` 恰有两条 reject（`正式→试焙`，
  `seal=正式印·CR-圣多美-16`，request_id 与两路请求对应）；`audit_log` 两条
  `revert-reject`；主册 `roast_batch` 中 CR 仅 id=2 且 `正式`，`BATC-02` 仍为唯一试焙行。
- 边界回归：observer 回改 → 403「只读账号不可写」；新建 `草稿` 批回改 `试焙` → 200（可降集合内放行），
  试焙→试焙幂等 200；非法状态在 batches 与 beans 通用路由均 400；静态新 JS/CSS 正常送达。

## 5. 脚本清单

- `scripts/cr_f14_seed_fixture.py`：向指定 `COFFROAST_DATA` 幂等播种 CR 全链（独立于 boot，便于复现）。
- `scripts/cr_f14_dual_revert.py`：标准库实现的两路屏障并发双请求抢回改 + 七项闸口断言，退出码即结论。
- `scripts/cr_f14_page_walk.py`：五页 HTML/API/策略徽章/齐套灯/影子对账依次巡检。

> 范围说明：本段只处理「定档回退」（batches_svc / policy / rules 三处写口与三支测试）。
> 标语中提到的 `packs_svc` 封袋册↔出厂条账实对账属相邻切口，未在本段改动；
> `roast_gate` 作为齐套灯读口已同步消费本闸策略。
