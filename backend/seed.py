# -*- coding: utf-8 -*-
from __future__ import annotations
from db import connect, ensure_db, now_iso
from auth import ensure_users


def seed_data() -> None:
    ensure_users()
    ensure_db()
    with connect() as conn:
        # 任取第一业务表判断是否已有种子
        first = 'green_bean'
        n = conn.execute(f"SELECT COUNT(*) AS c FROM {first}").fetchone()["c"]
        if n:
            return
        conn.execute("INSERT INTO green_bean(bean_lot, origin, kg, status, note, actor, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", ['BEAN-01', 'ORIG-01', 11.0, '草稿', 'seed-beans', 'seeder', now_iso(), now_iso()])
        conn.execute("INSERT INTO roast_batch(batch_no, bean_lot, charge_kg, status, note, actor, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", ['BATC-02', 'BEAN-02', 12.0, '试焙', 'seed-batches', 'seeder', now_iso(), now_iso()])
        conn.execute("INSERT INTO roast_curve(curve_no, batch_no, ramp_c, status, note, actor, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", ['CURV-03', 'BATC-03', 13.0, '待开', 'seed-curves', 'seeder', now_iso(), now_iso()])
        conn.execute("INSERT INTO first_crack(crack_no, batch_no, crack_c, status, note, actor, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", ['CRAC-04', 'BATC-04', 14.0, '未记', 'seed-cracks', 'seeder', now_iso(), now_iso()])
        conn.execute("INSERT INTO bean_cool(cool_no, batch_no, exit_c, status, note, actor, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", ['COOL-05', 'BATC-05', 15.0, '降温中', 'seed-cools', 'seeder', now_iso(), now_iso()])
        conn.execute("INSERT INTO cup_color(cup_no, batch_no, agtron, status, note, actor, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", ['CUP_-06', 'BATC-06', 16.0, '待测', 'seed-cups', 'seeder', now_iso(), now_iso()])
        conn.execute("INSERT INTO moisture_recheck(moist_no, batch_no, pct, status, note, actor, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", ['MOIS-07', 'BATC-07', 17.0, '未测', 'seed-moistures', 'seeder', now_iso(), now_iso()])
        conn.execute("INSERT INTO pack_seal(pack_no, batch_no, bag_code, status, note, actor, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", ['PACK-08', 'BATC-08', 'BAG_-08', '草稿', 'seed-packs', 'seeder', now_iso(), now_iso()])
        conn.commit()


# CR-F14 定档回退场景夹具：熟豆质检线 CR-圣多美-16 全链定格「正式」档。
# 仅在缺失时按业务键补位（幂等）；由 http_core.boot() 在服务启动时调用。
# 注意：pytest 三支 CR 用例各自建临时库并自行造夹具，只调用 seed_data()，不触发本补位。
CR_F14_KEY = 'CR-圣多美-16'

CR_F14_CHAIN = [
    ('green_bean', 'bean_lot', CR_F14_KEY, {
        'bean_lot': CR_F14_KEY, 'origin': '圣多美 São Tomé', 'kg': 60.0,
        'status': '正式', 'note': 'CR-F14 生豆入仓盯线批号', 'actor': 'cr-f14-seed'}),
    ('roast_batch', 'batch_no', CR_F14_KEY, {
        'batch_no': CR_F14_KEY, 'bean_lot': CR_F14_KEY, 'charge_kg': 12.0,
        'status': '正式',
        'note': 'CR-F14 值守日志：烘焙批已定格正式档；工艺台回改试焙本闸必拒',
        'actor': 'cr-f14-seed'}),
    ('roast_curve', 'curve_no', 'CURV-CR16', {
        'curve_no': 'CURV-CR16', 'batch_no': CR_F14_KEY, 'ramp_c': 196.5,
        'status': '正式', 'note': '温升曲线定格 · CR-圣多美-16', 'actor': 'cr-f14-seed'}),
    ('first_crack', 'crack_no', 'CRAC-CR16', {
        'crack_no': 'CRAC-CR16', 'batch_no': CR_F14_KEY, 'crack_c': 196.8,
        'status': '正式', 'note': '一爆标记定格 · CR-圣多美-16', 'actor': 'cr-f14-seed'}),
    ('bean_cool', 'cool_no', 'COOL-CR16', {
        'cool_no': 'COOL-CR16', 'batch_no': CR_F14_KEY, 'exit_c': 32.0,
        'status': '正式', 'note': '出豆冷却定格 · CR-圣多美-16', 'actor': 'cr-f14-seed'}),
    ('cup_color', 'cup_no', 'CUP-CR16', {
        'cup_no': 'CUP-CR16', 'batch_no': CR_F14_KEY, 'agtron': 62.5,
        'status': '正式', 'note': '色泽杯测定格 · CR-圣多美-16', 'actor': 'cr-f14-seed'}),
    ('moisture_recheck', 'moist_no', 'MOIS-CR16', {
        'moist_no': 'MOIS-CR16', 'batch_no': CR_F14_KEY, 'pct': 10.8,
        'status': '正式', 'note': '含水复测定格 · CR-圣多美-16', 'actor': 'cr-f14-seed'}),
    ('pack_seal', 'pack_no', 'PACK-CR16', {
        'pack_no': 'PACK-CR16', 'batch_no': CR_F14_KEY, 'bag_code': 'BAG-CR-圣多美-16',
        'status': '正式', 'note': '出厂封袋账实 · CR-圣多美-16', 'actor': 'cr-f14-seed'}),
]


def seed_cr_f14_fixture() -> dict:
    """幂等补位 CR-圣多美-16 正式档主链；返回 inserted/existing 计数。"""
    ensure_db()
    inserted = 0
    existing = 0
    with connect() as conn:
        for table, key_col, key_val, values in CR_F14_CHAIN:
            hit = conn.execute(
                f"SELECT id FROM {table} WHERE {key_col}=?", (key_val,)
            ).fetchone()
            if hit:
                existing += 1
                continue
            cols = list(values.keys()) + ['created_at', 'updated_at']
            row = dict(values)
            ts = now_iso()
            row['created_at'] = ts
            row['updated_at'] = ts
            ph = ', '.join('?' for _ in cols)
            conn.execute(
                f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({ph})",
                [row[c] for c in cols],
            )
            inserted += 1
        conn.commit()
    return {'key': CR_F14_KEY, 'inserted': inserted, 'existing': existing}
