/**
 * 遗传风险计算器 — 前端
 *
 * 流程：搜索疾病 → 点击 → 弹层勾家族史 → 计算出结果
 */

(function () {
  'use strict';

  const $ = (id) => document.getElementById(id);

  const API_BASE = (function () {
    let p = window.location.pathname.replace(/\/[^/]*\.html?$/i, '');
    if (!p.endsWith('/')) p += '/';
    return p;
  })();
  const api = (path) => API_BASE + path.replace(/^\//, '');

  // ---------- 状态 ----------
  const state = {
    query: '',
    results: [],
    selected: null,
    family: {
      self: 'unaffected',
      parent: 'unknown',
      sibling: 'unknown',
      grandparent: 'unknown',
      aunt_uncle: 'unknown',
    },
    timer: null,
  };

  const FAMILY_ROWS = [
    { key: 'self', label: '你自己' },
    { key: 'parent', label: '父母' },
    { key: 'sibling', label: '兄弟姐妹' },
    { key: 'grandparent', label: '祖父母 / 外祖父母' },
    { key: 'aunt_uncle', label: '叔伯姑舅姨' },
  ];

  // ============================================================
  // 搜索
  // ============================================================

  function initSearch() {
    const input = $('searchInput');
    const clear = $('searchClear');

    input.addEventListener('input', () => {
      const q = input.value.trim();
      state.query = q;
      clear.hidden = !q;

      if (state.timer) clearTimeout(state.timer);
      state.timer = setTimeout(() => doSearch(q), 180);
    });

    input.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') {
        input.value = '';
        input.dispatchEvent(new Event('input'));
      }
    });

    clear.addEventListener('click', () => {
      input.value = '';
      input.dispatchEvent(new Event('input'));
      input.focus();
    });

    // 首次加载：显示精选
    doSearch('');

    // 快捷标签
    document.querySelectorAll('.quick-tag').forEach(tag => {
      tag.addEventListener('click', () => {
        input.value = tag.dataset.q;
        input.dispatchEvent(new Event('input'));
        input.focus();
      });
    });
  }

  async function doSearch(q) {
    const box = $('searchResults');
    const empty = $('searchEmpty');

    try {
      const res = await fetch(api('/api/search?q=' + encodeURIComponent(q) + '&limit=40'));
      const data = await res.json();

      state.results = data.diseases || [];

      if (!state.results.length) {
        box.hidden = true;
        empty.hidden = false;
        empty.textContent = q
          ? `没有找到「${q}」相关的疾病。试试换个别名，或输入基因名（如 BRCA1）`
          : '数据库加载失败';
        return;
      }

      empty.hidden = true;
      box.hidden = false;

      box.innerHTML = state.results.map(r => `
        <button class="result-item" data-omim="${esc(r.omim)}">
          <div class="ri-main">
            <span class="ri-name">${esc(r.name)}</span>
            ${r.has_zh && r.name_en
              ? `<span class="ri-en">${esc(r.name_en)}</span>`
              : ''}
          </div>
          <div class="ri-meta">
            <span class="ri-gene">${esc(r.primary_gene || r.genes[0] || '—')}</span>
            <span class="ri-inherit">${esc(r.inherit_cn)}</span>
            ${r.featured ? '<span class="ri-hot">常见</span>' : ''}
          </div>
        </button>
      `).join('');

      box.querySelectorAll('.result-item').forEach(el => {
        el.addEventListener('click', () => {
          const r = state.results.find(x => x.omim === el.dataset.omim);
          if (r) openModal(r);
        });
      });

    } catch (e) {
      box.hidden = true;
      empty.hidden = false;
      empty.textContent = '搜索失败：' + e.message;
    }
  }

  // ============================================================
  // 弹层
  // ============================================================

  function openModal(disease) {
    state.selected = disease;
    state.family = {
      self: 'unaffected',
      parent: 'unknown',
      sibling: 'unknown',
      grandparent: 'unknown',
      aunt_uncle: 'unknown',
    };

    $('mdName').textContent = disease.name;
    const meta = [];
    if (disease.primary_gene) meta.push(disease.primary_gene);
    if (disease.genes && disease.genes.length > 1) {
      meta.push('等 ' + disease.gene_count + ' 个基因');
    }
    meta.push(disease.inherit_cn);
    $('mdMeta').textContent = meta.join(' · ');

    renderFamily();

    $('modalMask').hidden = false;
    document.body.style.overflow = 'hidden';
    setTimeout(() => $('modalClose').focus(), 60);
  }

  function closeModal() {
    $('modalMask').hidden = true;
    document.body.style.overflow = '';
  }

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
          syncFamilyUI();
        });
      });
    });

    syncFamilyUI();
  }

  function syncFamilyUI() {
    document.querySelectorAll('.fam-row').forEach(rowEl => {
      const key = rowEl.dataset.key;
      const val = state.family[key];
      rowEl.querySelectorAll('.opt').forEach(btn => {
        btn.className = 'opt';
        if (btn.dataset.val === val) {
          btn.classList.add(
            val === 'affected' ? 'sel-yes'
              : val === 'unaffected' ? 'sel-no' : 'sel-unknown'
          );
        }
      });
    });
  }

  // ============================================================
  // 计算
  // ============================================================

  async function calculate() {
    if (!state.selected) return;

    const btn = $('calcBtn');
    btn.disabled = true;
    btn.textContent = '计算中…';

    try {
      const res = await fetch(api('/api/risk/calc'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          omim: state.selected.omim,
          family: state.family,
        }),
      });

      const data = await res.json();
      if (!res.ok || data.ok === false) {
        throw new Error(data.error || '计算失败');
      }

      closeModal();
      renderResult(data);

    } catch (e) {
      alert('计算失败：' + e.message);
    } finally {
      btn.disabled = false;
      btn.innerHTML = `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M12 3v18M3 12h18"/></svg>计算风险`;
    }
  }

  // ============================================================
  // 结果
  // ============================================================

  function renderResult(r) {
    const d = r.disease;
    const box = $('resultArea');

    // 已患病
    if (r.risk_level === 'already_affected') {
      box.innerHTML = `<div class="res-card high">
        <div class="res-disease">${esc(d.name)} · ${esc(d.gene || '')} · ${esc(d.inherit_cn)}</div>
        <div class="affected-note">
          <strong>你已确诊该病。</strong><br><br>
          本次评估的是「传给下一代」的风险：
          <ul>${(r.explanation || []).map(e => `<li>${esc(e)}</li>`).join('')}</ul>
        </div>
      </div>`;
      box.scrollIntoView({ behavior: 'smooth', block: 'start' });
      return;
    }

    const risk = r.final_risk;
    const base = r.baseline_risk;
    const level = r.risk_level;
    const hasBase = base !== null && base !== undefined;

    const fmt = (v) => v < 0.01 ? v.toFixed(4)
      : v < 1 ? v.toFixed(3)
      : v < 10 ? v.toFixed(2) : v.toFixed(1);

    let compareHtml = '';
    if (hasBase) {
      const maxVal = Math.max(risk, base, 0.001);
      const youPct = Math.max(3, (risk / maxVal) * 100);
      const basePct = Math.max(3, (base / maxVal) * 100);
      compareHtml = `
        <div class="compare-block">
          <div class="cb-title">与普通人群对比</div>
          <div class="cb-row">
            <span class="cb-label">你</span>
            <div class="cb-track">
              <div class="cb-fill you ${level}" style="width:${youPct}%">${fmt(risk)}%</div>
            </div>
          </div>
          <div class="cb-row">
            <span class="cb-label">普通人</span>
            <div class="cb-track">
              <div class="cb-fill base" style="width:${basePct}%">${fmt(base)}%</div>
            </div>
          </div>
        </div>`;
    } else {
      compareHtml = `
        <div class="no-base-note">
          <div class="nbn-title">该病属于罕见病，暂无公开的人群发病率数据</div>
          <div class="nbn-text">
            上面显示的是<strong>遗传概率</strong>——即「如果家族中有人患病，你会遗传到该突变的可能性」。
            这不是绝对患病风险。
          </div>
          <div class="nbn-text">
            罕见病指患病率低于 1/2000 的疾病，全球多为个案报告，难以统计确切的人群基线。
          </div>
        </div>`;
    }

    box.innerHTML = `<div class="res-card ${level}">
      <div class="res-disease">${esc(d.name)} · ${esc(d.gene || '')} · ${esc(d.inherit_cn)}</div>

      <div class="res-main">
        <span class="res-num ${level}">${fmt(risk)}</span>
        <span class="res-unit">%</span>
      </div>
      <span class="res-level ${level}">${esc(r.risk_level_cn || '')}</span>
      <div class="res-unit-label">${esc(d.unit || '遗传风险')}</div>

      ${compareHtml}

      <div class="block">
        <div class="block-title">为什么是这个结果</div>
        ${(r.explanation || []).map(t => `<div class="block-item">${esc(t)}</div>`).join('')}
      </div>

      <div class="block">
        <div class="block-title">接下来可以做什么</div>
        ${(d.advice || []).map(t => `<div class="advice-item">${esc(t)}</div>`).join('')}
      </div>

      <details class="tech">
        <summary>展开计算细节</summary>
        <div class="tech-grid">
          ${r.carrier_probability !== undefined
            ? `<div class="tech-box"><div class="tech-k">携带概率</div><div class="tech-v">${fmt(r.carrier_probability)}%</div></div>`
            : ''}
          ${hasBase
            ? `<div class="tech-box"><div class="tech-k">人群基线</div><div class="tech-v">${fmt(base)}%</div></div>`
            : ''}
          <div class="tech-box"><div class="tech-k">OMIM</div><div class="tech-v">${esc(d.omim || '—')}</div></div>
          <div class="tech-box"><div class="tech-k">遗传方式</div><div class="tech-v" style="font-size:11.5px">${esc(d.inherit_cn)}</div></div>
        </div>
        ${d.genes && d.genes.length
          ? `<div class="tech-note"><strong>相关基因：</strong>${d.genes.map(esc).join('、')}</div>`
          : ''}
        <div class="tech-note"><strong>数据来源：</strong>HPO（Human Phenotype Ontology）、OMIM</div>
        <div class="tech-note"><strong>计算耗时：</strong>${r.elapsed_ms} ms</div>
      </details>
    </div>`;

    box.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  // ============================================================
  // 工具
  // ============================================================

  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  }

  function init() {
    initSearch();

    $('modalClose').addEventListener('click', closeModal);
    $('modalMask').addEventListener('click', (e) => {
      if (e.target === $('modalMask')) closeModal();
    });
    $('calcBtn').addEventListener('click', calculate);

    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && !$('modalMask').hidden) closeModal();
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
