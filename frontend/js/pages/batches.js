/* 咖啡烘焙曲线台 · 烘焙批（CR-F14 定档回退单轨闸） */
(function () {
  const api = "/api/batches";
  const title = "烘焙批";
  const TRIAL_FAMILY = ["试焙", "草稿", "试煮", "试凝", "试拆", "试配"];
  let rows = [];
  let policy = null;
  let writable = false;

  function showRejectDetail(html) {
    const box = document.getElementById("reject-detail");
    if (!box) return;
    box.classList.remove("hidden");
    box.innerHTML = html;
    const close = document.getElementById("btn-reject-close");
    if (close) close.onclick = clearRejectDetail;
  }
  function clearRejectDetail() {
    const box = document.getElementById("reject-detail");
    if (box) { box.classList.add("hidden"); box.innerHTML = ""; }
  }

  function statusChip(status) {
    const st = String(status || "");
    if (st === "正式") return '<span class="chip bad seal">正式徽章</span>';
    if (TRIAL_FAMILY.includes(st)) return `<span class="chip ok">${CF.esc(st)}</span>`;
    return `<span class="chip warn">${CF.esc(st || "未态")}</span>`;
  }

  function viewMap() {
    const m = {};
    ((policy && policy.batch_views) || []).forEach((v) => { m[v.batch_no] = v; });
    return m;
  }

  function renderTable() {
    const el = document.getElementById("data-table");
    if (!el) return;
    if (!rows.length) { el.innerHTML = '<p class="muted">暂无数据</p>'; return; }
    const vmap = viewMap();
    let html = '<table><thead><tr>' +
      "<th>id</th><th>batch_no</th><th>bean_lot</th><th>charge_kg</th>" +
      "<th>烘焙列表状态</th><th>工艺策略徽章/回试灯</th><th>回改试焙</th><th>note</th>" +
      "</tr></thead><tbody>";
    rows.forEach((r) => {
      const v = vmap[r.batch_no];
      const isOfficial = r.status === "正式";
      const light = v
        ? `<span class="chip ${v.tone === "bad" ? "bad" : (v.light_ok ? "ok" : "warn")}">${CF.esc(v.light_label)}</span>`
        : '<span class="chip warn">策略未加载</span>';
      const action = writable
        ? `<button type="button" class="btn-revert" data-id="${r.id}" data-no="${CF.esc(r.batch_no || "")}">回改试焙</button>`
        : '<button type="button" class="btn-revert" disabled>只读账号</button>';
      html += `<tr class="${isOfficial ? "row-official" : ""}">
        <td>${r.id ?? ""}</td>
        <td class="mono">${CF.esc(r.batch_no ?? "")}</td>
        <td>${CF.esc(r.bean_lot ?? "")}</td>
        <td>${r.charge_kg ?? ""}</td>
        <td>${statusChip(r.status)}</td>
        <td>${statusChip(v ? v.badge : r.status)} ${light}</td>
        <td>${action}</td>
        <td>${CF.esc(r.note ?? "")}</td>
      </tr>`;
    });
    html += "</tbody></table>";
    el.innerHTML = html;
    el.querySelectorAll(".btn-revert[data-id]").forEach((btn) => {
      btn.onclick = () => revertRow(Number(btn.dataset.id), btn.dataset.no, btn);
    });
  }

  async function refresh() {
    const data = await CF.get(api);
    rows = data.items || [];
    renderTable();
    const sum = await CF.get(api + "/summary");
    document.getElementById("summary-box").textContent = JSON.stringify(sum, null, 2);
  }

  function renderCross() {
    const el = document.getElementById("list-policy-cross");
    if (!el) return;
    if (!policy || !rows.length) { el.innerHTML = ""; return; }
    const vmap = viewMap();
    const lines = rows.map((r) => {
      const v = vmap[r.batch_no];
      if (!v) return { ok: false, text: `✗ ${r.batch_no}:工艺策略缺详情` };
      const badgeMatch = v.badge === r.status;
      const officialLocked = r.status !== "正式" ||
        (v.can_revert_trial === false && v.light_ok === false && v.tone === "bad");
      return {
        ok: badgeMatch && officialLocked,
        text: `烘焙列表 ${r.batch_no}：列表=${r.status || ""} ↔ 策略徽章=${v.badge} / 回试灯=${v.light_label}`,
      };
    });
    const allOk = lines.every((l) => l.ok);
    el.innerHTML =
      `<div class="cross-line ${allOk ? "cross-ok" : "cross-bad"}">烘焙列表 ↔ 工艺策略核对：` +
      `${allOk ? "全部一致（正式批均钉正式徽章、回试灯红；试焙轨独立）" : "存在对不上的轨态，需立即复核"}</div>` +
      `<ul class="cross-list">${lines.map((l) =>
        `<li class="${l.ok ? "cross-ok" : "cross-bad"}">${CF.esc(l.text)}</li>`).join("")}</ul>`;
  }

  async function loadPolicy() {
    const box = document.getElementById("policy-track-box");
    if (!box) return;
    try {
      policy = await CF.get("/api/policy");
      const lock = policy.track_lock || {};
      let html = `<p class="muted">${CF.esc(lock.rule_zh || "定档轨策略未下发")}</p>` +
        `<p>定档：<span class="chip bad seal">${CF.esc(lock.official_status || "正式")}</span>` +
        `　回改目标：<span class="chip ok">${CF.esc(lock.trial_status || "试焙")}</span>` +
        `　可降集合 ${(lock.revert_allowed_from || []).length} 态（${CF.esc((lock.revert_forbidden_from || []).join("/") || "正式")} 在外）` +
        `　单轨：${lock.single_track ? "是" : "否"}</p>`;
      const views = policy.batch_views || [];
      if (views.length) {
        html += '<table><thead><tr><th>batch_no</th><th>策略状态</th><th>徽章</th><th>所属轨</th><th>回改许可灯</th></tr></thead><tbody>' +
          views.map((v) => `<tr>
            <td class="mono">${CF.esc(v.batch_no)}</td>
            <td>${CF.esc(v.status)}</td>
            <td><span class="chip ${v.tone === "bad" ? "bad seal" : "ok"}">${CF.esc(v.badge)}</span></td>
            <td>${CF.esc(v.track_label || v.track)}</td>
            <td><span class="chip ${v.tone === "bad" ? "bad" : (v.light_ok ? "ok" : "warn")}">${CF.esc(v.light_label)}</span></td>
          </tr>`).join("") + "</tbody></table>";
      }
      box.innerHTML = html;
      renderCross();
      renderTable();
    } catch (e) {
      box.textContent = "工艺策略加载失败：" + (e.message || e);
    }
  }

  async function revertRow(id, batchNo, btn) {
    if (btn) { btn.disabled = true; btn.textContent = "抢回改中…"; }
    const requestId = "ui-" + Date.now() + "-" + Math.random().toString(36).slice(2, 8);
    try {
      await CF.post(`${api}/${id}/status`, { status: "试焙", request_id: requestId });
      clearRejectDetail();
      CF.flash(`回改已写入：${batchNo} → 试焙（若为正式批本应被拒，请查闸口）`, false);
      await refresh();
      await loadPolicy();
    } catch (ex) {
      const reason = ex.message || String(ex);
      CF.flash(`回改被拒：${reason}`, true);
      const now = new Date().toLocaleString("zh-CN");
      showRejectDetail(
        `<strong>回改试焙被闸口拒入 · ${CF.esc(batchNo)}</strong><br/>` +
        `<span class="reject-reason">${CF.esc(reason)}</span><br/>` +
        `<span class="muted">拒因停在烘焙详情条 · ${CF.esc(now)} · 请求号 ${CF.esc(requestId)}` +
        ` · 主册保持正式档 · 试焙列不增 · 同窗单轨</span> ` +
        `<button type="button" id="btn-reject-close" class="reject-close">收起</button>`
      );
      await refresh();
      await loadPolicy();
    }
  }

  async function crossRead() {
    try {
      const ref = document.getElementById("cross-ref").value.trim();
      const out = await CF.get("/api/gate/snapshot?ref=" + encodeURIComponent(ref));
      document.getElementById("cross-out").textContent = JSON.stringify(out, null, 2);
      CF.renderReadiness(document.getElementById("readiness-box"), out.readiness);
    } catch (ex) { CF.flash(ex, true); }
  }

  function bind() {
    CF.wireChrome();
    document.getElementById("btn-refresh").onclick = () => {
      refresh().then(loadPolicy).catch((e) => CF.flash(e, true));
    };
    document.getElementById("btn-policy-refresh").onclick = () => {
      loadPolicy().catch((e) => CF.flash(e, true));
    };
    document.getElementById("action-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        const fd = new FormData(e.target);
        const body = {};
        fd.forEach((v, k) => { body[k] = v; });
        await CF.post(api, body);
        CF.flash(title + "已写入", false);
        e.target.reset();
        await refresh();
        await loadPolicy();
      } catch (ex) { CF.flash(ex, true); }
    };
    document.getElementById("btn-cross").onclick = () => crossRead();
  }

  async function start() {
    bind();
    try {
      await CF.boot(title);
      try {
        const me = await CF.get("/api/me");
        writable = !!(me.user && me.user.role === "dispatcher");
      } catch (_) { writable = false; }
      await refresh();
      await loadPolicy();
      await crossRead(); // 默认引用 CR-圣多美-16，进页即盯值守线批号
    } catch (e) { CF.flash(e, true); }
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
