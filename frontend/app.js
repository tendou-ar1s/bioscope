/**
 * BioScope 前端逻辑
 * 主入口：疾病探索（面向普通人）
 * 保留：专业序列分析 / 序列比对
 */

(function () {
  'use strict';

  const $ = (id) => document.getElementById(id);

  /**
   * API 基路径
   *
   * 页面可能部署在根路径（/）或子路径（/bioscope/）下。
   * 用绝对路径 '/api/xxx' 在子路径部署时会打到服务器根，导致 404 或返回 HTML。
   * 这里根据当前页面 URL 自动推导 API 前缀。
   */
  const API_BASE = (function () {
    let path = window.location.pathname;
    // 去掉末尾的 index.html 或文件名
    path = path.replace(/\/[^/]*\.html?$/i, '');
    // 确保以 / 结尾
    if (!path.endsWith('/')) path += '/';
    return path;
  })();

  function api(path) {
    return API_BASE + path.replace(/^\//, '');
  }

  const state = {
    examples: [],
    diseases: [],
    activeDisease: null,
    currentPanel: 'explore',
  };

  // ---------- 工具 ----------
  function setStatus(text, type = 'idle') {
    const el = $('status');
    $('statusText').textContent = text;
    el.className = 'status' + (type === 'busy' ? ' busy' : type === 'error' ? ' error' : '');
  }

  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  }

  function cleanSeq(raw) {
    return (raw || '')
      .split('\n').filter(l => !l.startsWith('>')).join('')
      .replace(/[^a-zA-Z]/g, '').toUpperCase().replace(/U/g, 'T');
  }

  async function postJSON(url, body) {
    const res = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    const data = await res.json().catch(() => ({ ok: false, error: '服务器返回了非 JSON 响应' }));
    if (!res.ok || data.ok === false) throw new Error(data.error || `HTTP ${res.status}`);
    return data;
  }

  function errorBox(msg) {
    return `<div class="error-box">
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2">
        <circle cx="12" cy="12" r="10"/><path d="M12 8v5M12 16h.01"/>
      </svg>
      <div>${esc(msg)}</div>
    </div>`;
  }

  // ============================================================
  // 标签切换
  // ============================================================
  function initTabs() {
    document.querySelectorAll('.tab').forEach(tab => {
      tab.addEventListener('click', () => {
        document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
        document.querySelectorAll('.panel').forEach(p => p.classList.remove('active'));
        tab.classList.add('active');
        $('panel-' + tab.dataset.panel).classList.add('active');
        state.currentPanel = tab.dataset.panel;
        window.scrollTo({ top: 0, behavior: 'smooth' });
      });
    });
  }

  // ============================================================
  // 疾病探索
  // ============================================================

  async function loadDiseases() {
    const grid = $('diseaseGrid');
    try {
      const res = await fetch(api('/api/diseases'));
      const data = await res.json();
      state.diseases = data.diseases || [];

      if (!state.diseases.length) {
        grid.innerHTML = errorBox('疾病列表加载失败');
        return;
      }

      grid.innerHTML = state.diseases.map(d => `
        <button class="disease-card" data-id="${d.id}">
          <span class="dc-arrow">›</span>
          <div class="dc-name">${esc(d.name)}</div>
          <div class="dc-alias">${esc(d.alias)}</div>
          <div class="dc-row">
            <span class="dc-gene">${esc(d.gene)}</span>
            <span>${esc(d.chromosome)}</span>
          </div>
          <div class="dc-row">
            <span class="dc-inherit">${esc(d.inheritance)}</span>
          </div>
          <div class="dc-tags">
            ${(d.tags || []).map(t => `<span class="dc-tag">${esc(t)}</span>`).join('')}
          </div>
        </button>
      `).join('');

      grid.querySelectorAll('.disease-card').forEach(card => {
        card.addEventListener('click', () => showDisease(card.dataset.id));
      });

    } catch (e) {
      grid.innerHTML = errorBox('疾病列表加载失败：' + e.message);
    }
  }

  async function showDisease(id) {
    // 高亮当前卡片
    document.querySelectorAll('.disease-card').forEach(c => {
      c.classList.toggle('active', c.dataset.id === id);
    });

    const box = $('diseaseDetail');
    box.innerHTML = `<div class="loading-box"><div class="spinner"></div>正在从 NCBI 调取 ${esc(id)} 的基因序列…</div>`;
    setStatus('获取基因序列中…', 'busy');

    // 滚动到详情
    setTimeout(() => {
      box.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }, 100);

    try {
      const res = await fetch(api('/api/disease/' + encodeURIComponent(id)));
      const data = await res.json();

      if (!res.ok || data.ok === false) {
        box.innerHTML = errorBox(data.error || '加载失败');
        setStatus('加载失败', 'error');
        return;
      }

      state.activeDisease = data;
      renderDiseaseDetail(data);
      setStatus(`已解读 ${data.disease.name} · ${data.elapsed_ms} ms`);

    } catch (e) {
      box.innerHTML = errorBox('加载失败：' + e.message);
      setStatus('加载失败', 'error');
    }
  }

  function renderDiseaseDetail(data) {
    const d = data.disease;
    const box = $('diseaseDetail');
    let html = '';

    // ---- 顶部信息 ----
    html += `<div class="detail-hero">
      <div class="dh-top">
        <span class="dh-title">${esc(d.name)}</span>
        <span class="dh-alias">${esc(d.alias)}</span>
      </div>
      <div class="dh-gene-line">
        <span class="dh-gene-btn">🧬 ${esc(d.gene)}</span>
        <span class="dh-gene-full">${esc(d.gene_full)}</span>
      </div>
      <div class="dh-facts">
        <div class="dh-fact">
          <div class="dh-fact-k">基因位置</div>
          <div class="dh-fact-v">${esc(d.chromosome)}</div>
        </div>
        <div class="dh-fact">
          <div class="dh-fact-k">遗传方式</div>
          <div class="dh-fact-v">${esc(d.inheritance)}</div>
        </div>
        <div class="dh-fact">
          <div class="dh-fact-k">人群分布</div>
          <div class="dh-fact-v">${esc(d.population)}</div>
        </div>
      </div>
    </div>`;

    // ---- 通俗解读（主体）----
    html += `<div class="plain-section">
      <div class="ps-label">这个病是怎么回事</div>
      <div class="plain-text">${esc(d.plain).replace(/\n/g, '<br>')}</div>
    </div>`;

    // ---- 洞察卡片 ----
    if (data.insights && data.insights.length) {
      html += `<div class="insight-list">
        ${data.insights.map(i => `
          <div class="insight-item ${i.icon}">
            <div class="ii-title">${esc(i.title)}</div>
            <div class="ii-text">${esc(i.text)}</div>
          </div>
        `).join('')}
      </div>`;
    }

    // ---- 技术细节（默认收起）----
    const src = data.sequence_source || {};
    const techContent = buildTechContent(data);

    html += `<div class="tech-toggle" id="techToggle">
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round">
        <path d="M6 9l6 6 6-6"/>
      </svg>
      展开技术细节（基因序列、ORF、突变位点）
    </div>
    <div class="tech-content" id="techContent">
      ${techContent}
    </div>`;

    box.innerHTML = html;

    // 技术细节折叠
    const toggle = $('techToggle');
    const content = $('techContent');
    if (toggle && content) {
      toggle.addEventListener('click', () => {
        const open = toggle.classList.toggle('open');
        content.classList.toggle('open', open);
        toggle.innerHTML = toggle.innerHTML.replace(
          open ? '展开技术细节（基因序列、ORF、突变位点）' : '收起技术细节',
          open ? '收起技术细节' : '展开技术细节（基因序列、ORF、突变位点）'
        );
      });
    }

    // 详情内也滚动到可视
    box.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  function buildTechContent(data) {
    const src = data.sequence_source || {};
    let h = '';

    // ---- 数据来源 ----
    h += `<div class="card">
      <div class="card-title">数据来源
        ${src.cached
          ? '<span class="source-badge">缓存</span>'
          : '<span class="source-badge live">实时获取</span>'}
      </div>
      <div class="seq-meta">
        <span>数据库：${esc(src.database || 'NCBI')}</span>
        <span>登录号：<span class="hl">${esc(src.accession || '—')}</span></span>
        ${src.url ? `<a href="${esc(src.url)}" target="_blank" rel="noopener">在 NCBI 查看 ↗</a>` : ''}
        ${data.sequence_length ? `<span>序列长度：${data.sequence_length.toLocaleString()} bp</span>` : ''}
      </div>
      ${src.header ? `<div class="hint" style="font-family:var(--mono);font-size:11.5px">${esc(src.header)}</div>` : ''}
      ${data.sequence_error ? `<div class="error-box" style="margin-top:12px">序列获取失败：${esc(data.sequence_error)}</div>` : ''}
    </div>`;

    // ---- 基础指标 ----
    if (data.basic) {
      const b = data.basic;
      h += `<div class="card">
        <div class="card-title">序列指标</div>
        <div class="stat-grid">
          <div class="stat-box"><div class="k">长度</div><div class="v">${b.length.toLocaleString()}<span class="unit">bp</span></div></div>
          <div class="stat-box"><div class="k">GC 含量</div><div class="v">${b.gc_content}<span class="unit">%</span></div></div>
          <div class="stat-box"><div class="k">AT 含量</div><div class="v">${b.at_content}<span class="unit">%</span></div></div>
          <div class="stat-box"><div class="k">分子量</div><div class="v">${(b.molecular_weight / 1000).toFixed(1)}<span class="unit">kDa</span></div></div>
        </div>
      </div>`;
    }

    // ---- 突变位点 ----
    const tech = data.disease.technical || {};
    if (Object.keys(tech).length) {
      h += `<div class="card">
        <div class="card-title">致病突变</div>
        <table class="data-table">
          <tbody>
            ${tech.mutation_type ? `<tr><td style="width:140px;color:var(--text-3)">突变类型</td><td>${esc(tech.mutation_type)}</td></tr>` : ''}
            ${tech.codon_change ? `<tr><td style="color:var(--text-3)">密码子变化</td><td class="hl">${esc(tech.codon_change)}</td></tr>` : ''}
            ${tech.aa_change ? `<tr><td style="color:var(--text-3)">氨基酸变化</td><td>${esc(tech.aa_change)}</td></tr>` : ''}
            ${tech.position ? `<tr><td style="color:var(--text-3)">常见位点</td><td>${esc(tech.position)}</td></tr>` : ''}
            ${tech.pathology ? `<tr><td style="color:var(--text-3)">病理机制</td><td>${esc(tech.pathology)}</td></tr>` : ''}
          </tbody>
        </table>
      </div>`;
    }

    // ---- ORF ----
    if (data.longest_orf) {
      const o = data.longest_orf;
      h += `<div class="card">
        <div class="card-title">最长开放阅读框</div>
        <div class="stat-grid">
          <div class="stat-box"><div class="k">核苷酸</div><div class="v">${o.length_nt}<span class="unit">bp</span></div></div>
          <div class="stat-box"><div class="k">氨基酸</div><div class="v">${o.length_aa}<span class="unit">aa</span></div></div>
        </div>
        ${o.protein_preview ? `<div class="hint" style="font-family:var(--mono);margin-top:12px">${esc(o.protein_preview)}${o.protein_preview.length >= 60 ? '…' : ''}</div>` : ''}
      </div>`;
    }

    // ---- 基因序列 ----
    if (data.sequence_preview) {
      h += `<div class="card">
        <div class="card-title">基因序列（前 400 bp）</div>
        <div class="seq-viewer">${colorizeSeq(data.sequence_preview)}</div>
        <div class="legend" style="margin-top:10px">
          <span><span class="swatch" style="background:#4db8ff"></span>A</span>
          <span><span class="swatch" style="background:#ff5c8a"></span>T</span>
          <span><span class="swatch" style="background:#ffc857"></span>G</span>
          <span><span class="swatch" style="background:#3ee8c4"></span>C</span>
        </div>
        ${data.sequence_length > 400
          ? `<div class="hint">完整序列共 ${data.sequence_length.toLocaleString()} bp，可在上方 NCBI 链接查看</div>`
          : ''}
      </div>`;
    }

    return h;
  }

  function colorizeSeq(seq) {
    return String(seq || '').split('').map(c => {
      const cls = 'nt-' + c.toLowerCase();
      return `<span class="${cls}">${c}</span>`;
    }).join('');
  }

  // ============================================================
  // 专业分析
  // ============================================================

  function initCounter() {
    const ta = $('sequenceInput');
    const counter = $('seqCounter');
    if (!ta) return;
    const update = () => {
      const n = cleanSeq(ta.value).length;
      counter.textContent = n.toLocaleString() + ' bp';
      counter.style.color = n > 50000 ? 'var(--pink)' : n > 0 ? 'var(--accent)' : 'var(--text-3)';
    };
    ta.addEventListener('input', update);

    const taA = $('seqA'), taB = $('seqB'), la = $('lenA'), lb = $('lenB');
    if (taA) {
      const updA = () => {
        const n = cleanSeq(taA.value).length;
        la.textContent = n.toLocaleString() + ' bp';
        la.style.color = n > 2000 ? 'var(--pink)' : 'var(--text-3)';
      };
      taA.addEventListener('input', updA);
    }
    if (taB) {
      const updB = () => {
        const n = cleanSeq(taB.value).length;
        lb.textContent = n.toLocaleString() + ' bp';
        lb.style.color = n > 2000 ? 'var(--pink)' : 'var(--text-3)';
      };
      taB.addEventListener('input', updB);
    }
  }

  function initFileInput() {
    const fi = $('fileInput');
    if (!fi) return;
    fi.addEventListener('change', (e) => {
      const file = e.target.files[0];
      if (!file) return;
      const reader = new FileReader();
      reader.onload = (ev) => {
        $('sequenceInput').value = ev.target.result;
        $('sequenceInput').dispatchEvent(new Event('input'));
        setStatus('已载入 ' + file.name);
      };
      reader.readAsText(file);
    });

    $('clearSeq')?.addEventListener('click', () => {
      $('sequenceInput').value = '';
      $('sequenceInput').dispatchEvent(new Event('input'));
      $('analyzeResults').innerHTML = '';
      setStatus('已清空');
    });
  }

  async function loadExamples() {
    try {
      const res = await fetch(api('/api/examples'));
      const data = await res.json();
      state.examples = data.examples || [];

      const box = $('examples');
      if (!box) return;
      box.innerHTML = '';
      state.examples.forEach((ex) => {
        const btn = document.createElement('button');
        btn.className = 'example-chip';
        btn.textContent = ex.name;
        btn.title = ex.desc;
        btn.addEventListener('click', () => {
          $('sequenceInput').value = ex.seq;
          $('sequenceInput').dispatchEvent(new Event('input'));
          setStatus('已载入示例：' + ex.name);
        });
        box.appendChild(btn);
      });
    } catch (e) {
      console.warn('示例加载失败', e);
    }
  }

  async function doAnalyze() {
    const raw = $('sequenceInput').value;
    const seq = cleanSeq(raw);
    if (!seq) { setStatus('请先输入序列', 'error'); return; }
    if (seq.length > 50000) {
      $('analyzeResults').innerHTML = errorBox(`序列长度 ${seq.length.toLocaleString()} bp 超过上限 50,000 bp。`);
      setStatus('序列过长', 'error');
      return;
    }

    const btn = $('analyzeBtn');
    btn.disabled = true;
    setStatus('分析中…', 'busy');
    $('analyzeResults').innerHTML = '<div class="loading-box"><div class="spinner"></div>正在分析序列特征…</div>';

    try {
      const data = await postJSON(api('/api/analyze'), { sequence: raw, type: 'dna' });
      renderAnalyzeResult(data);
      setStatus(`分析完成 · ${data.elapsed_ms} ms`);
    } catch (e) {
      $('analyzeResults').innerHTML = errorBox(e.message);
      setStatus('分析失败', 'error');
    } finally {
      btn.disabled = false;
    }
  }

  function renderAnalyzeResult(r) {
    const b = r.basic;
    let html = '';

    html += `<div class="card">
      <div class="card-title">基础统计 <span class="badge">${r.elapsed_ms} ms</span></div>
      <div class="stat-grid">
        <div class="stat-box"><div class="k">序列长度</div><div class="v">${b.length.toLocaleString()}<span class="unit">bp</span></div></div>
        <div class="stat-box"><div class="k">GC 含量</div><div class="v">${b.gc_content}<span class="unit">%</span></div></div>
        <div class="stat-box"><div class="k">AT 含量</div><div class="v">${b.at_content}<span class="unit">%</span></div></div>
        <div class="stat-box"><div class="k">分子量</div><div class="v">${(b.molecular_weight / 1000).toFixed(1)}<span class="unit">kDa</span></div></div>
        <div class="stat-box"><div class="k">Tm (Wallace)</div><div class="v">${b.tm_wallace}<span class="unit">°C</span></div></div>
        <div class="stat-box"><div class="k">GC-skew</div><div class="v">${b.gc_skew}</div></div>
      </div>
    </div>`;

    html += `<div class="card">
      <div class="card-title">碱基组成</div>
      ${bar('A', b.base_counts.A, b.length, '#4db8ff')}
      ${bar('T', b.base_counts.T, b.length, '#ff5c8a')}
      ${bar('G', b.base_counts.G, b.length, '#ffc857')}
      ${bar('C', b.base_counts.C, b.length, '#3ee8c4')}
      ${b.base_counts.N > 0 ? bar('N', b.base_counts.N, b.length, '#5a6d87') : ''}
    </div>`;

    if (r.gc_profile && r.gc_profile.length) {
      html += `<div class="card">
        <div class="card-title">GC 含量分布</div>
        <div style="display:flex;align-items:flex-end;gap:1px;height:80px">
          ${r.gc_profile.map(p => {
            const h = Math.max(2, p.gc);
            const color = p.gc > 60 ? '#ff5c8a' : p.gc > 40 ? '#3ee8c4' : '#4db8ff';
            return `<div style="flex:1;height:${h}%;background:${color};opacity:0.75;border-radius:1px" title="位置 ${p.pos}: ${p.gc}%"></div>`;
          }).join('')}
        </div>
        <div class="legend">
          <span><span class="swatch" style="background:#4db8ff"></span>GC &lt; 40%</span>
          <span><span class="swatch" style="background:#3ee8c4"></span>40-60%</span>
          <span><span class="swatch" style="background:#ff5c8a"></span>GC &gt; 60%</span>
        </div>
      </div>`;
    }

    if (r.orfs) {
      if (r.orfs.length) {
        html += `<div class="card">
          <div class="card-title">开放阅读框 (ORF) <span class="badge">找到 ${r.orf_total} 个</span></div>
          <table class="data-table">
            <thead><tr><th>起点</th><th>终点</th><th>长度</th><th>氨基酸</th><th>框</th><th>序列片段</th></tr></thead>
            <tbody>
              ${r.orfs.slice(0, 10).map(o => `<tr>
                <td class="hl">${o.start}</td><td>${o.end}</td>
                <td class="hl">${o.length_nt} bp</td><td>${o.length_aa} aa</td>
                <td>${o.frame > 0 ? '+' : ''}${o.frame}</td>
                <td>${esc(o.sequence || '')}</td>
              </tr>`).join('')}
            </tbody>
          </table>
          ${r.orf_truncated ? '<div class="hint">序列超过 20,000 bp，ORF 扫描仅在前 20,000 bp 内进行</div>' : ''}
        </div>`;
      } else {
        html += `<div class="card">
          <div class="card-title">开放阅读框 (ORF)</div>
          <div class="hint">未找到长度 ≥ 30 bp 的完整 ORF。可能原因：序列较短、缺少起始密码子 ATG 或终止密码子。</div>
        </div>`;
      }
    }

    if (r.codon && r.codon.total_codons > 0) {
      const top = r.codon.usage.filter(u => u.count > 0).slice(0, 12);
      html += `<div class="card">
        <div class="card-title">密码子使用偏好 <span class="badge">${r.codon.total_codons} 个密码子</span></div>
        <div class="stat-grid" style="margin-bottom:16px">
          <div class="stat-box"><div class="k">GC3s</div><div class="v">${r.codon.gc3s}<span class="unit">%</span></div></div>
          <div class="stat-box"><div class="k">第三位偏好</div><div class="v small">${r.codon.gc3s > 50 ? '偏好 G/C' : '偏好 A/T'}</div></div>
        </div>
        <table class="data-table">
          <thead><tr><th>密码子</th><th>氨基酸</th><th>次数</th><th>频率</th><th>RSCU</th></tr></thead>
          <tbody>
            ${top.map(u => `<tr>
              <td class="hl">${u.codon}</td><td>${esc(u.aa_cn)}</td>
              <td>${u.count}</td><td>${u.freq}%</td>
              <td class="${u.rscu > 1.5 ? 'hl' : ''}">${u.rscu}</td>
            </tr>`).join('')}
          </tbody>
        </table>
      </div>`;
    }

    if (r.restriction && r.restriction.length) {
      html += `<div class="card">
        <div class="card-title">限制性酶切位点 <span class="badge">${r.restriction.length} 种酶</span></div>
        <table class="data-table">
          <thead><tr><th>酶</th><th>识别序列</th><th>位点数</th><th>位置（前 10 个）</th></tr></thead>
          <tbody>
            ${r.restriction.slice(0, 15).map(e => `<tr>
              <td class="hl">${e.enzyme}</td><td>${e.site}</td><td>${e.count}</td>
              <td>${e.positions.slice(0, 10).map(p => p.pos).join(', ')}${e.count > 10 ? ' …' : ''}</td>
            </tr>`).join('')}
          </tbody>
        </table>
      </div>`;
    }

    $('analyzeResults').innerHTML = html;
  }

  function bar(name, count, total, color) {
    const pct = total ? (count / total * 100) : 0;
    return `<div class="bar-row">
      <div class="bar-label"><span class="name">${name}</span><span class="val">${count.toLocaleString()} (${pct.toFixed(1)}%)</span></div>
      <div class="bar-track"><div class="bar-fill" style="width:${pct}%;background:${color}"></div></div>
    </div>`;
  }

  // ============================================================
  // 序列比对
  // ============================================================

  async function doAlign() {
    const rawA = $('seqA').value, rawB = $('seqB').value;
    const a = cleanSeq(rawA), b = cleanSeq(rawB);
    if (!a || !b) { setStatus('请提供两条序列', 'error'); return; }
    if (a.length > 2000 || b.length > 2000) {
      $('alignResults').innerHTML = errorBox(`比对序列长度上限 2,000 bp（当前 ${a.length} 和 ${b.length}）。`);
      setStatus('序列过长', 'error');
      return;
    }

    const btn = $('alignBtn');
    btn.disabled = true;
    setStatus('比对中…', 'busy');
    $('alignResults').innerHTML = '<div class="loading-box"><div class="spinner"></div>正在执行序列比对…</div>';

    try {
      const data = await postJSON(api('/api/align'), {
        seq1: rawA, seq2: rawB, method: $('alignMethod').value,
      });
      renderAlignResult(data);
      setStatus(`比对完成 · ${data.elapsed_ms} ms`);
    } catch (e) {
      $('alignResults').innerHTML = errorBox(e.message);
      setStatus('比对失败', 'error');
    } finally {
      btn.disabled = false;
    }
  }

  function renderAlignResult(r) {
    let html = '';

    if (r.skipped) {
      html += `<div class="card">
        <div class="card-title">比对结果</div>
        <div class="hint">${esc(r.reason || '序列间无显著相似性，已跳过精细比对')}</div>
      </div>`;
      if (r.quick) html += renderQuickStats(r.quick);
      $('alignResults').innerHTML = html;
      return;
    }

    html += `<div class="card">
      <div class="card-title">${esc(r.algorithm)} <span class="badge">${r.elapsed_ms} ms</span></div>
      <div class="stat-grid">
        <div class="stat-box"><div class="k">比对得分</div><div class="v">${r.score}</div></div>
        <div class="stat-box"><div class="k">一致性</div><div class="v">${r.identity}<span class="unit">%</span></div></div>
        <div class="stat-box"><div class="k">相似度</div><div class="v">${r.similarity}<span class="unit">%</span></div></div>
        <div class="stat-box"><div class="k">对齐长度</div><div class="v">${r.aligned_length}<span class="unit">bp</span></div></div>
        <div class="stat-box"><div class="k">匹配</div><div class="v">${r.matches}</div></div>
        <div class="stat-box"><div class="k">错配 / 空位</div><div class="v small">${r.mismatches} / ${r.gaps}</div></div>
      </div>
      ${r.complexity ? `<div class="hint" style="margin-top:14px"><strong>复杂度</strong>：时间 ${esc(r.complexity.time)}；空间 ${esc(r.complexity.space)}</div>` : ''}
      ${r.selection ? `<div class="hint">${esc(r.selection)}</div>` : ''}
    </div>`;

    if (r.aligned_seq1 && r.aligned_seq2) {
      html += `<div class="card">
        <div class="card-title">比对可视化 <span class="badge">前 300 bp</span></div>
        ${renderAlignmentView(r.aligned_seq1, r.aligned_seq2)}
        <div class="legend">
          <span><span class="swatch" style="background:#3ee8c4"></span>匹配</span>
          <span><span class="swatch" style="background:#ff5c8a"></span>错配</span>
          <span><span class="swatch" style="background:#ffc857"></span>空位</span>
        </div>
        ${r.display_truncated ? '<div class="hint">对齐结果较长，仅显示前 3,000 个字符</div>' : ''}
      </div>`;
    }

    if (r.quick) html += renderQuickStats(r.quick);

    $('alignResults').innerHTML = html;
  }

  function renderAlignmentView(a1, a2) {
    const WIDTH = 60;
    const ROWS = Math.min(5, Math.ceil(Math.min(a1.length, 300) / WIDTH));
    let out = '';

    for (let row = 0; row < ROWS; row++) {
      const start = row * WIDTH;
      const end = Math.min(start + WIDTH, a1.length);
      const s1 = a1.slice(start, end);
      const s2 = a2.slice(start, end);

      let midHtml = '';
      for (let i = 0; i < s1.length; i++) {
        if (s1[i] === '-' || s2[i] === '-') midHtml += '<span class="align-mid"> </span>';
        else if (s1[i] === s2[i]) midHtml += '<span class="same">|</span>';
        else midHtml += '<span class="align-mid">.</span>';
      }

      const colorize = (s) => {
        let h = '';
        for (let i = 0; i < s.length; i++) {
          const c1 = s1[i], c2 = s2[i];
          let cls = 'match';
          if (c1 === '-' || c2 === '-') cls = 'gap';
          else if (c1 !== c2) cls = 'mismatch';
          h += `<span class="${cls}">${esc(s[i])}</span>`;
        }
        return h;
      };

      out += `<div class="align-line"><span class="pos">${start + 1}</span><span class="seq">${colorize(s1)}</span></div>`;
      out += `<div class="align-line"><span class="pos"></span><span class="seq">${midHtml}</span></div>`;
      out += `<div class="align-line"><span class="pos"></span><span class="seq">${colorize(s2)}</span></div>`;
      out += '<div style="height:8px"></div>';
    }

    return `<div class="align-view">${out}</div>`;
  }

  function renderQuickStats(q) {
    return `<div class="card">
      <div class="card-title">快速相似度评估 <span class="badge">${esc(q.algorithm || '')}</span></div>
      <div class="stat-grid">
        <div class="stat-box"><div class="k">编辑距离</div><div class="v">${q.edit_distance}</div></div>
        <div class="stat-box"><div class="k">估计相似度</div><div class="v">${q.estimated_similarity}<span class="unit">%</span></div></div>
        <div class="stat-box"><div class="k">8-mer Jaccard</div><div class="v">${q.kmer_jaccard}<span class="unit">%</span></div></div>
        <div class="stat-box"><div class="k">共享 k-mer</div><div class="v">${q.shared_kmers}</div></div>
      </div>
      ${q.shared_regions && q.shared_regions.length ? `
        <div style="margin-top:16px">
          <div class="card-title" style="font-size:13px">共享片段（k-mer 锚点）</div>
          <table class="data-table">
            <thead><tr><th>序列1 区间</th><th>序列2 区间</th><th>k-mer 命中</th><th>估计一致性</th></tr></thead>
            <tbody>
              ${q.shared_regions.slice(0, 5).map(r => `<tr>
                <td>${r.seq1_start}–${r.seq1_end}</td>
                <td>${r.seq2_start}–${r.seq2_end}</td>
                <td class="hl">${r.kmer_hits}</td>
                <td>${r.estimated_identity}%</td>
              </tr>`).join('')}
            </tbody>
          </table>
        </div>` : ''}
    </div>`;
  }

  // ============================================================
  // 初始化
  // ============================================================

  function init() {
    initTabs();
    initCounter();
    initFileInput();
    loadExamples();
    loadDiseases();

    $('analyzeBtn')?.addEventListener('click', doAnalyze);
    $('alignBtn')?.addEventListener('click', doAlign);

    $('loadExample')?.addEventListener('click', () => {
      if (state.examples.length) {
        const ex = state.examples[0];
        $('sequenceInput').value = ex.seq;
        $('sequenceInput').dispatchEvent(new Event('input'));
        setStatus('已载入示例：' + ex.name);
      }
    });

    $('loadAlignExample')?.addEventListener('click', () => {
      const a = state.examples.find(x => x.name.includes('示例 A'));
      const b = state.examples.find(x => x.name.includes('示例 B'));
      if (a && b) {
        $('seqA').value = a.seq;
        $('seqB').value = b.seq;
        $('seqA').dispatchEvent(new Event('input'));
        $('seqB').dispatchEvent(new Event('input'));
        setStatus('已载入比对示例（含 3 处突变）');
      }
    });

    document.addEventListener('keydown', (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
        if (state.currentPanel === 'analyze') doAnalyze();
        if (state.currentPanel === 'align') doAlign();
      }
    });

    fetch(api('/api/health')).then(r => r.json()).then(d => {
      setStatus('就绪 · 内存可用 ' + (d.memory_available_mb > 0 ? d.memory_available_mb + ' MB' : '—'));
    }).catch(() => setStatus('就绪'));
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
