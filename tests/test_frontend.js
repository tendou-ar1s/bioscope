/**
 * BioScope 前端浏览器测试
 * 用 Chrome headless 实际执行页面 JS，验证交互逻辑
 */

const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');

const CHROME = 'C:\\Users\\yzk\\AppData\\Local\\Google\\Chrome\\Application\\chrome.exe';
const BASE = process.argv[2] || 'http://127.0.0.1:5001';
const OUT_DIR = path.join(__dirname, '..', '.test-out');

if (!fs.existsSync(OUT_DIR)) fs.mkdirSync(OUT_DIR, { recursive: true });

/**
 * 生成测试页：注入检测脚本，把结果写进 DOM
 */
function makeTestPage(name, testCode) {
  const page = `<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>TEST-${name}</title></head>
<body style="margin:0;background:#050810">
<div id="RESULT" style="color:#0f0;background:#000;font:11px monospace;padding:12px;white-space:pre-wrap;min-height:300px"></div>
<iframe id="app" src="${BASE}/" style="width:1280px;height:900px;border:0"></iframe>
<script>
const log = [];
function say(s) { log.push(s); document.getElementById('RESULT').textContent = log.join('\\n'); }
function done() { document.title = 'DONE'; }

const iframe = document.getElementById('app');
let attempts = 0;

iframe.addEventListener('load', function () {
  attempts++;
  const w = iframe.contentWindow;

  // 只处理第一次加载
  if (attempts > 1) return;

  setTimeout(function () {
    try {
      ${testCode}
    } catch (e) {
      say('EXCEPTION: ' + e.message);
      done();
    }
  }, 1500);
});

// 超时保护
setTimeout(function () { say('TIMEOUT'); done(); }, 25000);
</script></body></html>`;

  const file = path.join(OUT_DIR, `test-${name}.html`);
  fs.writeFileSync(file, page, 'utf8');
  return file;
}

function runTest(name, testCode) {
  // 测试页必须和应用同源，所以放到应用目录下
  const appDir = path.join(__dirname, '..', 'frontend');
  const file = makeTestPage(name, testCode);
  const target = path.join(appDir, `_test_${name}.html`);
  fs.copyFileSync(file, target);

  const url = `${BASE}/_test_${name}.html`;
  const out = path.join(OUT_DIR, `dom-${name}.html`);

  try {
    const html = execFileSync(CHROME, [
      '--headless=new', '--disable-gpu', '--no-sandbox',
      '--virtual-time-budget=22000',
      '--dump-dom', url,
    ], { encoding: 'utf8', timeout: 60000, maxBuffer: 20 * 1024 * 1024 });

    fs.writeFileSync(out, html, 'utf8');

    const m = html.match(/<div id="RESULT"[^>]*>([\s\S]*?)<\/div>/);
    const text = m ? m[1]
      .replace(/&lt;/g, '<').replace(/&gt;/g, '>')
      .replace(/&amp;/g, '&').replace(/&quot;/g, '"') : '(无输出)';

    return { ok: true, text };
  } catch (e) {
    return { ok: false, text: 'CHROME ERROR: ' + e.message };
  } finally {
    try { fs.unlinkSync(target); } catch (e) {}
  }
}

// ============================================================
console.log('='.repeat(68));
console.log('  BioScope 前端浏览器测试');
console.log('  目标: ' + BASE);
console.log('='.repeat(68));
console.log();

let passed = 0, failed = 0;

function report(name, result, expectPass) {
  console.log('【' + name + '】');
  console.log(result.text.split('\n').map(l => '  ' + l).join('\n'));
  if (expectPass) {
    passed++;
    console.log('  ✅ 通过\n');
  } else {
    failed++;
    console.log('  ❌ 失败\n');
  }
}

// ---------- 测试 1: 疾病列表加载 ----------
{
  const r = runTest('diseases', `
    const doc = w.document;
    setTimeout(function () {
      const cards = doc.querySelectorAll('.disease-card');
      say('疾病卡片数: ' + cards.length);
      if (cards.length === 10) {
        say('✅ 10 个卡片全部渲染');
      } else {
        say('❌ 预期 10，实际 ' + cards.length);
      }
      // 检查卡片内容
      if (cards.length) {
        const first = cards[0];
        say('首卡名称: ' + (first.querySelector('.dc-name') || {}).textContent);
        say('首卡基因: ' + (first.querySelector('.dc-gene') || {}).textContent);
      }
      done();
    }, 2500);
  `);
  report('疾病卡片墙渲染', r, r.text.includes('✅') && !r.text.includes('❌'));
}

// ---------- 测试 2: 点击疾病卡片 ----------
{
  const r = runTest('click', `
    const doc = w.document;
    setTimeout(function () {
      const card = doc.querySelector('.disease-card');
      if (!card) { say('❌ 找不到卡片'); done(); return; }
      card.click();
      say('已点击卡片: ' + card.dataset.id);

      setTimeout(function () {
        const detail = doc.getElementById('diseaseDetail');
        const html = detail.innerHTML;
        say('详情区长度: ' + html.length + ' 字符');

        const checks = [
          ['标题', '.dh-title'],
          ['基因徽章', '.dh-gene-btn'],
          ['事实卡', '.dh-fact'],
          ['通俗解读', '.plain-section'],
          ['洞察卡', '.insight-item'],
          ['折叠按钮', '#techToggle'],
          ['技术内容', '#techContent'],
        ];
        let allOk = true;
        checks.forEach(function (c) {
          const el = detail.querySelector(c[1]);
          const ok = !!el;
          say((ok ? '  ✅ ' : '  ❌ ') + c[0] + ': ' + (ok ? '存在' : '缺失'));
          if (!ok) allOk = false;
        });

        const insightCount = detail.querySelectorAll('.insight-item').length;
        say('洞察卡数量: ' + insightCount);
        if (insightCount < 3) { say('  ❌ 洞察卡不足'); allOk = false; }

        // 检查技术内容是折叠状态
        const tech = detail.querySelector('#techContent');
        say('技术内容默认折叠: ' + (!tech.classList.contains('open') ? '✅' : '❌'));

        say(allOk ? '✅ 详情渲染完整' : '❌ 详情渲染不完整');
        done();
      }, 3000);
    }, 2500);
  `);
  report('点击疾病显示详情', r, r.text.includes('✅ 详情渲染完整'));
}

// ---------- 测试 3: 技术细节折叠 ----------
{
  const r = runTest('toggle', `
    const doc = w.document;
    setTimeout(function () {
      const card = doc.querySelector('.disease-card');
      card.click();

      setTimeout(function () {
        const toggle = doc.getElementById('techToggle');
        const content = doc.getElementById('techContent');
        if (!toggle || !content) { say('❌ 找不到折叠元素'); done(); return; }

        const before = content.classList.contains('open');
        say('初始状态: ' + (before ? '展开' : '折叠'));

        toggle.click();

        setTimeout(function () {
          const after = content.classList.contains('open');
          say('点击后: ' + (after ? '展开' : '折叠'));

          if (!before && after) {
            say('✅ 展开正常');
            // 检查技术内容有内容
            const cards = content.querySelectorAll('.card');
            say('技术卡片数: ' + cards.length);
            const seqViewer = content.querySelector('.seq-viewer');
            say('序列展示: ' + (seqViewer ? '存在 (' + seqViewer.textContent.length + ' 字符)' : '缺失'));
          } else {
            say('❌ 展开失败');
          }
          done();
        }, 800);
      }, 3000);
    }, 2500);
  `);
  report('技术细节折叠展开', r, r.text.includes('✅ 展开正常'));
}

// ---------- 测试 4: 标签页切换 ----------
{
  const r = runTest('tabs', `
    const doc = w.document;
    setTimeout(function () {
      const tabs = doc.querySelectorAll('.tab');
      say('标签数: ' + tabs.length);

      let allOk = true;
      tabs.forEach(function (tab) {
        const panelId = 'panel-' + tab.dataset.panel;
        const panel = doc.getElementById(panelId);
        const ok = !!panel;
        say((ok ? '  ✅ ' : '  ❌ ') + tab.textContent + ' → ' + panelId);
        if (!ok) allOk = false;
      });

      // 切换测试
      if (tabs.length >= 2) {
        tabs[1].click();
        setTimeout(function () {
          const active = doc.querySelector('.panel.active');
          say('切换后激活面板: ' + (active ? active.id : '无'));
          say(active && active.id === 'panel-' + tabs[1].dataset.panel
            ? '✅ 切换正常' : '❌ 切换异常');
          done();
        }, 500);
      } else {
        done();
      }
    }, 2500);
  `);
  report('标签页切换', r, r.text.includes('✅ 切换正常'));
}

// ---------- 测试 5: 控制台错误检测 ----------
{
  const r = runTest('errors', `
    const doc = w.document;
    // 收集 iframe 内的错误
    const errors = [];
    try {
      w.addEventListener('error', function (e) {
        errors.push(e.message);
      });
    } catch (e) {}

    setTimeout(function () {
      // 检查关键全局对象
      say('页面标题: ' + doc.title);
      say('状态栏: ' + (doc.getElementById('statusText') || {}).textContent);

      // 检查 API_BASE 是否正确（通过请求测试）
      const testUrl = w.location.pathname.replace(/\\/[^/]*\\.html?$/i, '').replace(/\\/$/, '') + '/api/health';
      say('推导的 API 路径: ' + testUrl);

      const xhr = new w.XMLHttpRequest();
      xhr.open('GET', testUrl, true);
      xhr.onload = function () {
        say('健康检查 HTTP: ' + xhr.status);
        try {
          const data = JSON.parse(xhr.responseText);
          say('返回 JSON: ' + (data.ok ? '✅ ok=true' : '❌ ok 缺失'));
        } catch (e) {
          say('❌ 返回非 JSON');
        }
        say(errors.length ? '❌ JS 错误: ' + errors.join('; ') : '✅ 无 JS 错误');
        done();
      };
      xhr.onerror = function () { say('❌ 请求失败'); done(); };
      xhr.send();
    }, 2500);
  `);
  report('API 路径与运行时错误', r, r.text.includes('✅ ok=true') && r.text.includes('✅ 无 JS 错误'));
}

// ============================================================
console.log('='.repeat(68));
console.log('  结果: ' + passed + ' 通过 / ' + failed + ' 失败');
console.log('='.repeat(68));

process.exit(failed === 0 ? 0 : 1);
