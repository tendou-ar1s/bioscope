"""
遗传风险计算 API 验证

测试所有 HTTP 端点与边界情况
"""

import json
import sys
import urllib.request
import urllib.error

BASE = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:5001'

passed = 0
failed = 0


def check(name, cond, detail=''):
    global passed, failed
    if cond:
        passed += 1
        print('  ✅ %s%s' % (name, ('  ' + detail) if detail else ''))
    else:
        failed += 1
        print('  ❌ %s%s' % (name, ('  ' + detail) if detail else ''))


def get(path, timeout=30):
    try:
        req = urllib.request.Request(BASE + path, headers={'User-Agent': 'test'})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode('utf-8'))
        except Exception:
            return e.code, None
    except Exception as e:
        return None, {'error': str(e)}


def post(path, body, timeout=30):
    try:
        data = json.dumps(body).encode('utf-8')
        req = urllib.request.Request(
            BASE + path, data=data,
            headers={'Content-Type': 'application/json'}, method='POST')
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
print('  遗传风险计算 API 验证')
print('  目标: %s' % BASE)
print('=' * 70)
print()

# ---------- 1. 疾病列表 ----------
print('【1】疾病列表')
print('-' * 70)

st, data = get('/api/risk/diseases')
diseases = (data or {}).get('diseases', [])
check('GET /api/risk/diseases', st == 200 and len(diseases) == 10, '%d 个疾病' % len(diseases))

# 检查每个疾病字段
missing = [d['name'] for d in diseases
           if not all(k in d for k in ['id', 'name', 'gene', 'inherit_cn', 'unit'])]
check('疾病字段完整', not missing, ', '.join(missing) if missing else '10 个全部完整')

print()

# ---------- 2. 基本计算 ----------
print('【2】风险计算')
print('-' * 70)

# 2.1 无家族史
st, data = post('/api/risk/calculate', {
    'disease_id': 'brca-breast',
    'family': {'self': 'unaffected'}
})
check('无家族史计算成功', st == 200 and data.get('ok'),
      '%.1f%%' % (data or {}).get('final_risk', 0))

# 2.2 父母患病（显性）
st, data = post('/api/risk/calculate', {
    'disease_id': 'brca-breast',
    'family': {'self': 'unaffected', 'parent': 'affected'}
})
ok = st == 200 and abs(data.get('final_risk', 0) - 35.0) < 0.1
check('父母患病 → 35%（50%×70%）', ok, '%.1f%%' % (data or {}).get('final_risk', 0))

# 2.3 隐性：同胞患病
st, data = post('/api/risk/calculate', {
    'disease_id': 'pku',
    'family': {'self': 'unaffected', 'sibling': 'affected'}
})
carrier = (data or {}).get('detail', {}).get('self_carrier_prob', 0)
check('同胞患病 → 携带 2/3', abs(carrier - 66.67) < 0.1, '%.2f%%' % carrier)

# 2.4 已患病
st, data = post('/api/risk/calculate', {
    'disease_id': 'huntington',
    'family': {'self': 'affected'}
})
check('已患病 → 正确识别',
      data.get('risk_level') == 'already_affected',
      (data or {}).get('summary', '')[:40])

print()

# ---------- 3. 所有疾病可算 ----------
print('【3】全部 10 个疾病')
print('-' * 70)

all_ok = True
for d in diseases:
    st, data = post('/api/risk/calculate', {
        'disease_id': d['id'],
        'family': {'self': 'unaffected', 'parent': 'unknown'}
    })
    ok = st == 200 and data.get('ok') and 0 <= data.get('final_risk', -1) <= 100
    if not ok:
        all_ok = False
        print('  ❌ %s' % d['name'])
    else:
        print('  ✅ %-14s %8.3f%%  %s' % (
            d['name'], data['final_risk'], data.get('risk_level_cn', '')))

check('10 个疾病全部可计算', all_ok)

print()

# ---------- 4. 边界与异常 ----------
print('【4】边界与异常')
print('-' * 70)

# 缺疾病 id
st, data = post('/api/risk/calculate', {'family': {}})
check('缺 disease_id → 400', st == 400, 'HTTP %s' % st)

# 不存在的疾病
st, data = post('/api/risk/calculate', {'disease_id': 'not-exist', 'family': {}})
check('不存在的疾病 → 400', st == 400, 'HTTP %s' % st)

# 非法 family 值
st, data = post('/api/risk/calculate', {
    'disease_id': 'pku',
    'family': {'parent': 'garbage-value'}
})
check('非法 family 值 → 自动忽略', st == 200 and data.get('ok'), 'HTTP %s' % st)

# 空 family
st, data = post('/api/risk/calculate', {'disease_id': 'pku', 'family': {}})
check('空 family → 正常计算', st == 200 and data.get('ok'), 'HTTP %s' % st)

# 所有亲属都患病（极端情况）
st, data = post('/api/risk/calculate', {
    'disease_id': 'huntington',
    'family': {
        'self': 'unaffected', 'parent': 'affected',
        'sibling': 'affected', 'grandparent': 'affected',
        'aunt_uncle': 'affected'
    }
})
check('全部亲属患病 → 风险 ≤100%',
      0 <= (data or {}).get('final_risk', -1) <= 100,
      '%.1f%%' % (data or {}).get('final_risk', 0))

print()

# ---------- 5. 响应字段完整性 ----------
print('【5】响应字段完整性')
print('-' * 70)

st, data = post('/api/risk/calculate', {
    'disease_id': 'brca-breast',
    'family': {'parent': 'affected'}
})

REQUIRED = ['ok', 'final_risk', 'risk_level', 'baseline_risk',
            'explanation', 'detail', 'disease']

missing = [k for k in REQUIRED if k not in (data or {})]
check('响应字段完整', not missing, ', '.join(missing) if missing else '7 个字段齐备')

d = (data or {}).get('disease', {})
check('disease 含建议', bool(d.get('advice')), '%d 条建议' % len(d.get('advice') or []))
check('解释不为空', len((data or {}).get('explanation') or []) > 0,
      '%d 条解释' % len((data or {}).get('explanation') or []))

print()

# ---------- 6. 性能 ----------
print('【6】性能')
print('-' * 70)

import time
t0 = time.time()
st, data = post('/api/risk/calculate', {'disease_id': 'pku', 'family': {'parent': 'affected'}})
elapsed = (time.time() - t0) * 1000
check('单次计算 < 500ms', elapsed < 500, '%.0fms（含网络）' % elapsed)

server_ms = (data or {}).get('elapsed_ms', -1)
check('服务端计算 < 10ms', 0 <= server_ms < 10, '%.2fms' % server_ms)

print()
print('=' * 70)
print('  结果: %d 通过 / %d 失败' % (passed, failed))
print('=' * 70)

sys.exit(0 if failed == 0 else 1)
