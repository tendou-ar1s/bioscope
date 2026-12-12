/**
 * 遗传风险计算器 — 前端逻辑
 * 三步流程：选疾病 → 勾家族史 → 出结果
 */

(function () {
  'use strict';

  const $ = (id) => document.getElementById(id);

  // 根据页面路径推导 API 前缀（支持根路径与子路径部署）
  const API_BASE = (function () {
    let p = window.location.pathname.replace(/\/[^/]*\.html?$/i, '');
    if (!p.endsWith('/')) p += '/';
    return p;
  })();

  const api = (path) => API_BASE + path.replace(/^\//, '');

  // ---------- 状态 ----------
  const state = {
    diseases: [],
    selectedId: null,
    family: {
      self: 'unaffected',
      parent: 'unknown',
      sibling: 'unknown',
      grandparent: 'unknown',
      aunt_uncle: 'unknown',
    },
  };

  const FAMILY_ROWS = [
    { key: 'self', label: '你自己' },
    { key: 'parent', label: '父母' },
    { key: 'sibling', label: '兄弟姐妹' },
    { key: 'grandparent', label: '祖父母 / 外祖父母' },
    { key: 'aunt_uncle', label: '叔伯姑舅姨' },
  ];

  const INHERIT_DESC = {
    AD: '父母一方患病，子女约 50% 遗传',
    AR: '需父母双方都是携带者，子女约 25% 患病',
    XR: '男性发病，女性多为携带者',
  };

  // ============================================================
  // 初始化
  // ============================================================

  async function init() {
    await loadDiseases();
    renderFamily();
    bindEvents();
  }

  async function loadDiseases() {
    const box = $('diseaseChips');
    try {
      const res = await fetch(api('/api/risk/diseases'));
      const data = await res.json();
      state.diseases = data.diseases || [];

      if (!state.diseases.length) {
        box.innerHTML = '<div class="skeleton">疾病列表加载失败</div>';
        return;
      }

      box.innerHTML = state.diseases.map(d => `
        <button class="chip" data-id="${d.id}" data-inherit="${d.inherit}">
          <div class="chip-name">${esc(d.name)}</div>
          <div class="chip-meta">${esc(d.gene)}</div>
          <div class="chip-inherit">${esc(d.inherit_cn)}</div>
        </button>
      `).join('');

      box.querySelectorAll('.chip').forEach(chip => {
        chip.addEventListener('click', () => selectDisease(chip.dataset.id));
      });

    } catch (e) {
      box.innerHTML = '<div class="skeleton">加载失败：' + esc(e.message) + '</div>';
    }
  }

  function selectDisease(id) {
    state.selectedId = id;

    document.querySelectorAll('.chip').forEach(c => {
      c.classList.toggle('active', c.dataset.id === id);
    });

    $('step2').classList.remove('disabled');
    $('calcBtn').disabled = false;

    // 滚到第二步
    setTimeout(() => {
      $('step2').scrollIntoView({ behavior: 'smooth', block: 'center' });
    }, 120);

    // 清掉旧结果
    $('resultArea').innerHTML = '';
  }

  // ============================================================
  // 家族史
  // ============================================================

  function renderFamily() {
    const list = $('familyList');
    list.innerHTML = FAMILY_ROWS.map(row => `
      <div class="fam-row" data-key="${row.key}">
        <span class="fam-label">${row.label}</span>
        <div class="fam-opts">
          <button class="opt" data-val="affected">患过病</button>
          <button class="opt" data-val="unaffected">健康</button>
          <button class="opt" data-val="unknown">不清楚</button>
        </div>
      </div>
    `).join('');

    list.querySelectorAll('.fam-row').forEach(rowEl => {
      const key = rowEl.dataset.key;

      rowEl.querySelectorAll('.opt').forEach(btn => {
        btn.addEventListener('click', () => {
          state.family[key] = btn.dataset.val;
          updateFamilyUI();
        });
      });
    });

    updateFamilyUI();
  }

  function updateFamilyUI() {
    document.querySelectorAll('.fam-row').forEach(rowEl => {
      const key = rowEl.dataset.key;
      const val = state.family[key];

      rowEl.querySelectorAll('.opt').forEach(btn => {
        btn.className = 'opt';
        if (btn.dataset.val === val) {
          const cls = val === 'affected' ? 'sel-yes'
            : val === 'unaffected' ? 'sel-no' : 'sel-unknown';
          btn.classList.add(cls);
        }
      });
    });
  }

  // ============================================================
  // 计算
  // ============================================================

  async function calculate() {
    if (!state.selectedId) return;

    const btn = $('calcBtn');
    btn.disabled = true;
    btn.textContent = '计算中…';
    $('resultArea').innerHTML = '';

    try {
      const res = await fetch(api('/api/risk/calculate'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          disease_id: state.selectedId,
          family: state.family,
        }),
      });

      const data = await res.json();

      if (!res.ok || data.ok === false) {
        throw new Error(data.error || '计算失败');
      }

      renderResult(data);

    } catch (e) {
      $('resultArea').innerHTML = `<div class="result-card">
        <div class="affected-box">计算失败：${esc(e.message)}</div>
      </div>`;
    } finally {
      btn.disabled = false;
      btn.innerHTML = `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M12 3v18M3 12h18"/></svg>计算我的风险`;
    }
  }

  // ============================================================
  // 结果渲染
  // ============================================================

  function renderResult(r) {
    const d = r.disease;

    // 已患病特例
    if (r.risk_level === 'already_affected') {
      $('resultArea').innerHTML = `
        <div class="result-card high">
          <div class="res-disease">${esc(d.name)} · ${esc(d.gene)} · ${esc(d.inherit_cn)}</div>
          <div class="affected-box">
            <strong>你已确诊患有该病。</strong><br><br>
            本次计算评估的是「传给下一代」的风险：
            <ul style="margin:12px 0 0 20px;line-height:2">
              ${r.explanation.map(e => `<li>${esc(e)}</li>`).join('')}
            </ul>
          </div>
        </div>`;
      setTimeout(() => $('resultArea').scrollIntoView({ behavior: 'smooth', block: 'start' }), 100);
      return;
    }

    const risk = r.final_risk;
    const base = r.baseline_risk;
    const level = r.risk_level;

    // 数字格式化：小于 1% 保留 3 位，否则 1 位
    const fmt = (v) => v < 0.01 ? v.toFixed(4)
      : v < 1 ? v.toFixed(3)
      : v < 10 ? v.toFixed(2)
      : v.toFixed(1);

    // 对比条：以两者中较大者为 100%
    const maxVal = Math.max(risk, base, 0.001);
    const youPct = Math.max(3, (risk / maxVal) * 100);
    const basePct = Math.max(3, (base / maxVal) * 100);

    const levelCls = level;

    let html = `<div class="result-card ${levelCls}">
      <div class="res-disease">${esc(d.name)} · ${esc(d.gene)} · ${esc(d.inherit_cn)}</div>

      <div class="res-main">
        <div class="res-number ${levelCls}">${fmt(risk)}</div>
        <div class="res-unit">%</div>
      </div>
      <div class="res-level ${levelCls}">${esc(r.risk_level_cn || '')}</div>
      <div style="font-size:13.5px;color:var(--text-2);margin-bottom:4px">${esc(d.unit)}</div>

      <div class="compare-wrap">
        <div class="compare-title">与普通人群对比</div>
        <div class="compare-row">
          <span class="compare-label">你</span>
          <div class="compare-track">
            <div class="compare-fill you ${levelCls}" style="width:${youPct}%">${fmt(risk)}%</div>
          </div>
        </div>
        <div class="compare-row">
          <span class="compare-label">普通人</span>
          <div class="compare-track">
            <div class="compare-fill base" style="width:${basePct}%">${fmt(base)}%</div>
          </div>
        </div>
      </div>

      <div class="explain-block">
        <div class="explain-title">为什么是这个结果</div>
        ${(r.explanation || []).map(t => `<div class="explain-item">${esc(t)}</div>`).join('')}
      </div>

      <div class="advice-block">
        <div class="explain-title">接下来可以做什么</div>
        ${(d.advice || []).map(t => `<div class="advice-item">${esc(t)}</div>`).join('')}
      </div>

      <details class="res-tech">
        <summary>展开计算细节</summary>
        <div class="tech-grid">
          ${(r.carrier_probability !== undefined)
            ? `<div class="tech-box"><div class="tech-k">你携带突变的概率</div><div class="tech-v">${fmt(r.carrier_probability)}%</div></div>`
            : ''}
          ${(r.carrier_risk_if_carrier !== undefined)
            ? `<div class="tech-box"><div class="tech-k">携带者发病风险</div><div class="tech-v">${fmt(r.carrier_risk_if_carrier)}%</div></div>`
            : ''}
          <div class="tech-box"><div class="tech-k">人群基线</div><div class="tech-v">${fmt(base)}%</div></div>
          <div class="tech-box"><div class="tech-k">计算模型</div><div class="tech-v" style="font-size:11.5px">${esc((r.detail || {}).model || '—')}</div></div>
        </div>
        ${r.base_note ? `<div class="tech-note"><strong>基线依据：</strong>${esc(r.base_note)}</div>` : ''}
        ${r.carrier_note ? `<div class="tech-note"><strong>携带者风险依据：</strong>${esc(r.carrier_note)}</div>` : ''}
        <div class="tech-note"><strong>计算耗时：</strong>${r.elapsed_ms} ms</div>
      </details>
    </div>`;

    $('resultArea').innerHTML = html;
    setTimeout(() => {
      $('resultArea').scrollIntoView({ behavior: 'smooth', block: 'start' });
    }, 100);
  }

  // ============================================================
  // 工具
  // ============================================================

  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  }

  function bindEvents() {
    $('calcBtn').addEventListener('click', calculate);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
