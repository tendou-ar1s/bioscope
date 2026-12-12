#!/usr/bin/env python3
"""测试搜索与风险计算 API（本地/线上通用）"""

import json
import sys
import urllib.request
import urllib.parse
import urllib.error

BASE = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:5001'

passed = 0
failed = 0


def check(name, cond, detail=''):
    global passed, failed
    if cond:
        passed += 1
        print('  [PASS] %s %s' % (name, detail))
    else:
        failed += 1
        print('  [FAIL] %s %s' % (name, detail))


def get(path, timeout=20):
    try:
        req = urllib.request.Request(BASE + path, headers={'User-Agent': 'test'})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        return e.code, None
    except Exception as e:
        return None, {'error': str(e)}


def post(path, body, timeout=20):
    try:
        data = json.dumps(body).encode('utf-8')
        req = urllib.request.Request(BASE + path, data=data,
                                     headers={'Content-Type': 'application/json'},
                                     method='POST')
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode('utf-8'))
        except Exception:
            return e.code, None
    except Exception as e:
        return None, {'error': str(e)}


print('=' * 70)
print('  搜索与风险计算 API 测试')
print('  目标: %s' % BASE)
print('=' * 70)
print()

# ---------- 1. 统计 ----------
print('[1] 数据库统计')
st, d = get('/api/stats')
if st == 200 and d:
    check('GET /api/stats', True, '总数 %d, 中文名 %d' % (d.get('total', 0), d.get('zh_count', 0)))
else:
    check('GET /api/stats', False, 'HTTP %s' % st)

# ---------- 2. 搜索 ----------
print()
print('[2] 模糊搜索')
searches = [
    ('老年痴呆', '阿尔茨海默'),
    ('镰刀', '镰状细胞'),
    ('地贫', '地中海贫血'),
    ('血友病', '血友病'),
    ('BRCA1', '乳腺癌'),
    ('CFTR', '囊性纤维化'),
    ('苯丙酮尿症', '苯丙酮尿症'),
    ('侏儒', '软骨发育'),
    ('脆骨', '成骨不全'),
    ('马凡', '马凡'),
]

for q, expect in searches:
    st, d = get('/api/search?q=' + urllib.parse.quote(q))
    if st != 200 or not d or not d.get('diseases'):
        check('搜索「%s」' % q, False, '无结果')
        continue
    names = [x['name'] for x in d['diseases'][:5]]
    hit = any(expect in n for n in names)
    check('搜索「%s」' % q, hit, '→ %s' % (names[0][:20] if names else ''))

# ---------- 3. 无搜索词 ----------
print()
print('[3] 空搜索（返回精选）')
st, d = get('/api/search?q=')
check('空搜索返回精选', st == 200 and len((d or {}).get('diseases', [])) > 0,
      '%d 个' % len((d or {}).get('diseases', [])))

# ---------- 4. 风险计算 ----------
print()
print('[4] 风险计算')

# 4.1 有基线的疾病（镰状细胞贫血，隐性）
st, d = post('/api/risk/calc', {
    'omim': '603903',
    'family': {'self': 'unaffected', 'sibling': 'affected'}
})
if st == 200 and d and d.get('ok'):
    check('镰状细胞贫血（同胞患病）', True,
          '%.3f%% 携带%.1f%%' % (d.get('final_risk', 0), d.get('carrier_probability', 0)))
else:
    check('镰状细胞贫血', False, str(d)[:60] if d else 'HTTP %s' % st)

# 4.2 无基线的疾病（随机挑一个）
st, d2 = get('/api/search?q=Deafness&limit=1')
if d2 and d2.get('diseases'):
    omim = d2['diseases'][0]['omim']
    st, d = post('/api/risk/calc', {'omim': omim, 'family': {'parent': 'affected'}})
    ok = st == 200 and d and d.get('ok')
    check('无基线疾病也能计算', ok,
          '%s → %.2f%%' % (d2['diseases'][0]['name'][:16], (d or {}).get('final_risk', 0)))
else:
    check('无基线疾病', False, '找不到测试样本')

# 4.3 已患病
st, d = post('/api/risk/calc', {'omim': '603903', 'family': {'self': 'affected'}})
check('已患病识别', st == 200 and (d or {}).get('risk_level') == 'already_affected',
      (d or {}).get('risk_level', ''))

# 4.4 错误处理
st, d = post('/api/risk/calc', {'omim': '', 'family': {}})
check('缺 omim → 400', st == 400, 'HTTP %s' % st)

st, d = post('/api/risk/calc', {'omim': '999999', 'family': {}})
check('不存在的 omim → 404', st == 404, 'HTTP %s' % st)

# ---------- 5. 性能 ----------
print()
print('[5] 性能')
import time
t0 = time.time()
st, d = get('/api/search?q=癌')
search_ms = (time.time() - t0) * 1000
check('搜索 < 500ms', search_ms < 500, '%.0fms（%d 结果）' % (
    search_ms, len((d or {}).get('diseases', []))))

t0 = time.time()
st, d = post('/api/risk/calc', {'omim': '603903', 'family': {'parent': 'affected'}})
calc_ms = (time.time() - t0) * 1000
check('计算 < 500ms', calc_ms < 500, '%.0fms' % calc_ms)

print()
print('=' * 70)
print('  结果: %d 通过 / %d 失败' % (passed, failed))
print('=' * 70)

sys.exit(0 if failed == 0 else 1)
