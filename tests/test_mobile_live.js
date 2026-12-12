/**
 * BioScope 移动端与线上环境验证
 * 检查：子路径 API 推导、移动端布局、响应式
 */

const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');

const CHROME = 'C:\\Users\\yzk\\AppData\\Local\\Google\\Chrome\\Application\\chrome.exe';
const OUT_DIR = path.join(__dirname, '..', '.test-out');
if (!fs.existsSync(OUT_DIR)) fs.mkdirSync(OUT_DIR, { recursive: true });

const APP_DIR = path.join(__dirname, '..', 'frontend');

function runOnTarget(name, targetBase, testCode) {
  const page = `<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>T</title></head>
<body style="margin:0;background:#050810">
<div id="RESULT" style="color:#0f0;background:#000;font:11px monospace;padding:12px;white-space:pre-wrap;min-height:200px"></div>
<iframe id="app" src="${targetBase}/" style="width:390px;height:844px;border:0"></iframe>
<script>
const log = [];
function say(s) { log.push(s); document.getElementById('RESULT').textContent = log.join('\\n'); }
function done() { document.title = 'DONE'; }
const iframe = document.getElementById('app');
let loaded = false;
iframe.addEventListener('load', function () {
  if (loaded) return;
  loaded = true;
  setTimeout(function () {
    try {
      const w = iframe.contentWindow;
      const doc = w.document;
      ${testCode}
    } catch (e) { say('EXCEPTION: ' + e.message); done(); }
  }, 1500);
});
setTimeout(function () { say('TIMEOUT'); done(); }, 25000);
</script></body></html>`;

  const localFile = path.join(OUT_DIR, `m-${name}.html`);
  fs.writeFileSync(localFile, page, 'utf8');

  let testPath;
  if (targetBase.includes('47.99.114.48')) {
    // 线上：无法写文件，改用 app 自身页面 + 注入不可行
    // 退而求其次：直接检测线上 API 与静态资源
    testPath = null;
  } else {
    testPath = path.join(APP_DIR, `_m_${name}.html`);
    fs.copyFileSync(localFile, testPath);
  }

  if (!testPath) return null;

  const url = `${targetBase}/_m_${name}.html`;
  try {
    const html = execFileSync(CHROME, [
      '--headless=new', '--disable-gpu', '--no-sandbox',
      '--window-size=420,900',
      '--virtual-time-budget=22000', '--dump-dom', url,
    ], { encoding: 'utf8', timeout: 60000, maxBuffer: 20 * 1024 * 1024 });

    const m = html.match(/<div id="RESULT"[^>]*>([\s\S]*?)<\/div>/);
    return m ? m[1].replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&') : '(无输出)';
  } finally {
    try { fs.unlinkSync(testPath); } catch (e) {}
  }
}

console.log('='.repeat(68));
console.log('  BioScope 移动端与部署环境验证');
console.log('='.repeat(68));
console.log();

// ============================================================
console.log('【1】移动端布局（390x844 模拟手机）');
console.log('-' * 68);

const mobileResult = runOnTarget('layout', 'http://127.0.0.1:5001', `
  setTimeout(function () {
    // 检查视口
    say('视口宽度: ' + w.innerWidth + 'px');

    // 卡片是否单列
    const grid = doc.querySelector('.disease-grid');
    if (grid) {
      const cs = w.getComputedStyle(grid);
      say('网格列数: ' + cs.gridTemplateColumns.split(' ').length);
      const cols = cs.gridTemplateColumns.split(' ').length;
      say(cols === 1 ? '✅ 移动端单列布局' : '⚠️ 列数=' + cols + '（预期 1）');
    } else {
      say('❌ 找不到疾病网格');
    }

    // 检查是否有横向溢出
    const bodyW = doc.body.scrollWidth;
    say('body 滚动宽度: ' + bodyW + 'px');
    say(bodyW <= w.innerWidth + 2 ? '✅ 无横向溢出' : '❌ 横向溢出 ' + (bodyW - w.innerWidth) + 'px');

    // 检查卡片渲染
    setTimeout(function () {
      const cards = doc.querySelectorAll('.disease-card');
      say('卡片数: ' + cards.length);

      // 检查卡片是否可读（宽度合理）
      if (cards.length) {
        const rect = cards[0].getBoundingClientRect();
        say('首卡尺寸: ' + Math.round(rect.width) + ' x ' + Math.round(rect.height) + 'px');
        say(rect.width > 300 ? '✅ 卡片宽度合理' : '❌ 卡片过窄');
      }

      // 检查顶栏是否溢出
      const topbar = doc.querySelector('.topbar-inner');
      if (topbar) {
        const tr = topbar.getBoundingClientRect();
        say('顶栏宽度: ' + Math.round(tr.width) + 'px');
      }

      done();
    }, 2000);
  }, 2500);
`);

if (mobileResult) {
  console.log(mobileResult.split('\n').map(l => '  ' + l).join('\n'));
} else {
  console.log('  (跳过)');
}
console.log();

// ============================================================
console.log('【2】移动端点击疾病');
console.log('-' * 68);

const mobileClick = runOnTarget('click', 'http://127.0.0.1:5001', `
  setTimeout(function () {
    const card = doc.querySelector('.disease-card');
    if (!card) { say('❌ 无卡片'); done(); return; }
    card.click();
    say('已点击: ' + card.dataset.id);

    setTimeout(function () {
      const detail = doc.getElementById('diseaseDetail');
      say('详情长度: ' + detail.innerHTML.length);

      const title = detail.querySelector('.dh-title');
      say('标题: ' + (title ? title.textContent : '缺失'));

      // 检查事实卡在移动端是否单列/双列
      const facts = detail.querySelector('.dh-facts');
      if (facts) {
        const cs = w.getComputedStyle(facts);
        const cols = cs.gridTemplateColumns.split(' ').length;
        say('事实卡列数: ' + cols + '（移动端预期 1-2）');
      }

      // 检查详情区是否溢出
      const dr = detail.getBoundingClientRect();
      say('详情宽度: ' + Math.round(dr.width) + 'px');
      say(dr.width <= w.innerWidth + 2 ? '✅ 无溢出' : '❌ 溢出');

      // 检查洞察卡
      const insights = detail.querySelectorAll('.insight-item');
      say('洞察卡: ' + insights.length + ' 张');
      say(insights.length >= 3 ? '✅ 洞察卡正常' : '❌ 洞察卡不足');

      done();
    }, 3500);
  }, 2500);
`);

if (mobileClick) {
  console.log(mobileClick.split('\n').map(l => '  ' + l).join('\n'));
}
console.log();

// ============================================================
console.log('【3】线上环境（子路径部署）');
console.log('-' * 68);

// 线上无法注入测试页，改用 HTTP 直接验证
const https = require('http');

function fetchUrl(url) {
  return new Promise((resolve) => {
    const req = https.get(url, { timeout: 30000 }, (res) => {
      let data = '';
      res.on('data', (c) => data += c);
      res.on('end', () => resolve({ status: res.statusCode, body: data }));
    });
    req.on('error', (e) => resolve({ status: 0, body: '', error: e.message }));
    req.on('timeout', () => { req.destroy(); resolve({ status: 0, body: '', error: 'timeout' }); });
  });
}

(async () => {
  const LIVE = 'http://47.99.114.48/bioscope';

  const checks = [
    ['首页 HTML', LIVE + '/'],
    ['样式表', LIVE + '/style.css'],
    ['前端脚本', LIVE + '/app.js'],
    ['健康检查', LIVE + '/api/health'],
    ['疾病列表', LIVE + '/api/diseases'],
  ];

  let allOk = true;
  for (const [name, url] of checks) {
    const r = await fetchUrl(url);
    const ok = r.status === 200;
    console.log(`  ${ok ? '✅' : '❌'} ${name.padEnd(12)} HTTP ${r.status}  ${r.body.length} bytes`);
    if (!ok) allOk = false;

    // 特殊检查
    if (name === '疾病列表' && ok) {
      try {
        const d = JSON.parse(r.body);
        console.log(`     └ 疾病数: ${d.diseases ? d.diseases.length : 0}`);
        if (!d.diseases || d.diseases.length !== 10) allOk = false;
      } catch (e) {
        console.log(`     └ ❌ 非 JSON`);
        allOk = false;
      }
    }

    if (name === '前端脚本' && ok) {
      // 验证 API_BASE 逻辑存在
      const hasApiBase = r.body.includes('API_BASE');
      console.log(`     └ API_BASE 逻辑: ${hasApiBase ? '✅ 存在' : '❌ 缺失'}`);
      if (!hasApiBase) allOk = false;

      const hardcoded = r.body.match(/fetch\('\/api/g);
      console.log(`     └ 硬编码绝对路径: ${hardcoded ? '❌ 发现 ' + hardcoded.length + ' 处' : '✅ 无'}`);
      if (hardcoded) allOk = false;
    }
  }

  // 线上疾病详情（抽测一个）
  console.log();
  console.log('  ── 线上疾病详情抽测 ──');
  const r = await fetchUrl(LIVE + '/api/disease/brca-breast');
  if (r.status === 200) {
    try {
      const d = JSON.parse(r.body);
      console.log(`  ✅ 遗传性乳腺癌: ${d.sequence_length}bp → ${d.longest_orf ? d.longest_orf.length_aa : '?'}aa`);
      console.log(`     └ 洞察: ${(d.insights || []).length} 条, 序列预览: ${d.sequence_preview ? '有' : '无'}`);
      if (!d.sequence_preview || (d.insights || []).length < 3) allOk = false;
    } catch (e) {
      console.log('  ❌ 返回非 JSON');
      allOk = false;
    }
  } else {
    console.log(`  ❌ HTTP ${r.status}`);
    allOk = false;
  }

  console.log();
  console.log('='.repeat(68));
  console.log('  线上验证: ' + (allOk ? '✅ 全部通过' : '❌ 存在问题'));
  console.log('='.repeat(68));
})();
