"""
BioScope 全功能验证脚本
逐项测试所有 API 端点，输出详细报告
"""

import json
import sys
import time
import urllib.request
import urllib.error

BASE = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:5001'

passed = 0
failed = 0
warnings = []


def check(name, condition, detail=''):
    global passed, failed
    if condition:
        passed += 1
        print('  ✅ %s%s' % (name, ('  ' + detail) if detail else ''))
        return True
    else:
        failed += 1
        print('  ❌ %s%s' % (name, ('  ' + detail) if detail else ''))
        return False


def warn(msg):
    warnings.append(msg)
    print('  ⚠️  %s' % msg)


def get(path, timeout=60):
    try:
        req = urllib.request.Request(BASE + path, headers={'User-Agent': 'BioScope-test'})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode('utf-8'))
        except Exception:
            return e.code, None
    except Exception as e:
        return None, {'error': str(e)}


def post(path, body, timeout=90):
    try:
        data = json.dumps(body).encode('utf-8')
        req = urllib.request.Request(
            BASE + path, data=data,
            headers={'Content-Type': 'application/json', 'User-Agent': 'BioScope-test'},
            method='POST',
        )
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
print('  BioScope 全功能验证')
print('  目标: %s' % BASE)
print('=' * 70)
print()

# ============================================================
print('【1】基础端点')
print('-' * 70)

st, data = get('/api/health')
check('GET /api/health', st == 200 and data and data.get('ok'), 'HTTP %s' % st)

st, data = get('/api/diseases')
diseases = (data or {}).get('diseases', [])
check('GET /api/diseases', st == 200 and len(diseases) == 10, '%d 个疾病' % len(diseases))

st, data = get('/api/examples')
examples = (data or {}).get('examples', [])
check('GET /api/examples', st == 200 and len(examples) >= 4, '%d 个示例' % len(examples))

# ============================================================
print()
print('【2】疾病详情（逐个验证 10 个）')
print('-' * 70)

expected_genes = {
    'sickle-cell': ('HBB', 147),
    'cystic-fibrosis': ('CFTR', 1480),
    'pku': ('PAH', None),
    'alzheimer-fad': ('APP', None),
    'huntington': ('HTT', None),
    'brca-breast': ('BRCA1', None),
    'familial-hypercholesterolemia': ('LDLR', None),
    'hemophilia-a': ('F8', None),
    'thalassemia': ('HBB', 147),
    'achondroplasia': ('FGFR3', None),
}

disease_results = []
for d in diseases:
    did = d['id']
    t0 = time.time()
    st, data = get('/api/disease/' + did, timeout=120)
    elapsed = (time.time() - t0) * 1000

    ok = st == 200 and data and data.get('ok')
    if not ok:
        check('%s (%s)' % (d['name'], did), False, 'HTTP %s' % st)
        continue

    # 关键字段检查
    has_disease = bool(data.get('disease'))
    has_plain = bool((data.get('disease') or {}).get('plain'))
    has_insights = len(data.get('insights') or []) >= 3
    seq_ok = data.get('sequence_source', {}).get('fetched')
    has_preview = bool(data.get('sequence_preview'))
    has_orf = bool(data.get('longest_orf'))

    problems = []
    if not has_disease:
        problems.append('缺 disease')
    if not has_plain:
        problems.append('缺通俗解读')
    if not has_insights:
        problems.append('洞察不足3条')
    if not seq_ok:
        problems.append('序列未获取')
    if not has_preview:
        problems.append('缺序列预览')
    if not has_orf:
        problems.append('缺 ORF')

    if problems:
        check('%s (%s)' % (d['name'], d['gene']), False, ', '.join(problems))
    else:
        aa = data['longest_orf'].get('length_aa', 0)
        gene = (data.get('disease') or {}).get('gene', '?')
        check('%s (%s)' % (d['name'], gene), True,
              '%dbp → %daa, %d洞察, %.0fms' % (
                  data.get('sequence_length', 0), aa,
                  len(data.get('insights') or []), elapsed))

        # 验证预期基因
        exp = expected_genes.get(did)
        if exp and exp[0] != gene:
            warn('%s 基因不符：预期 %s，实际 %s' % (did, exp[0], gene))

        # 验证已知蛋白长度
        if exp and exp[1] and aa != exp[1]:
            warn('%s 蛋白长度异常：预期 %daa，实际 %daa' % (did, exp[1], aa))

    disease_results.append({
        'id': did,
        'name': d['name'],
        'gene': gene if ok else None,
        'aa': aa if ok else None,
        'elapsed': elapsed,
    })

# ============================================================
print()
print('【3】序列分析 API')
print('-' * 70)

hbb = None
for ex in examples:
    if 'HBB' in ex.get('name', ''):
        hbb = ex['seq']
        break

if hbb:
    st, data = post('/api/analyze', {'sequence': hbb, 'type': 'dna'})
    ok = st == 200 and data and data.get('ok')
    check('分析 HBB 序列', ok,
          '%dbp, GC %.2f%%, ORF %d 个' % (
              (data or {}).get('sequence_length', 0),
              (data or {}).get('basic', {}).get('gc_content', 0),
              (data or {}).get('orf_total', 0)) if ok else 'HTTP %s' % st)

    if ok:
        b = data['basic']
        check('  └ 字段完整', all(k in b for k in
              ['length', 'gc_content', 'at_content', 'molecular_weight', 'base_counts']))
        check('  └ GC+AT=100', abs(b['gc_content'] + b['at_content'] - 100) < 0.5,
              '%.2f + %.2f' % (b['gc_content'], b['at_content']))
        check('  └ 有密码子分析', data.get('codon', {}).get('total_codons', 0) > 0)
        check('  └ 有酶切位点', isinstance(data.get('restriction'), list))
        check('  └ 有GC曲线', len(data.get('gc_profile') or []) > 0)

# ============================================================
print()
print('【4】序列比对 API')
print('-' * 70)

a = 'ATGCGATCGTAGCTAGCTAGCTAGCTAGCGCGATATCGATCGATCGATCGATCGTAGCTAG'
b_seq = 'ATGCGATCGTAGCTAGCTAGCTAGCTTGCGCGATATCGATCGATCGATCGATCGTAGCTAG'

for method in ['auto', 'nw', 'sw', 'hirschberg']:
    st, data = post('/api/align', {'seq1': a, 'seq2': b_seq, 'method': method})
    ok = st == 200 and data and data.get('ok')
    if ok:
        check('比对 method=%s' % method, True,
              '%.1f%% 一致, 得分 %.1f' % (data.get('identity', 0), data.get('score', 0)))
    else:
        check('比对 method=%s' % method, False, 'HTTP %s' % st)

# 反向/相同序列
st, data = post('/api/align', {'seq1': a, 'seq2': a, 'method': 'auto'})
check('相同序列 → 100%一致', st == 200 and data and data.get('identity') == 100.0,
      '%.1f%%' % (data or {}).get('identity', 0))

# ============================================================
print()
print('【5】边界与异常处理')
print('-' * 70)

# 空序列
st, data = post('/api/analyze', {'sequence': '', 'type': 'dna'})
check('空序列 → 400 错误', st == 400, 'HTTP %s' % st)

# 只有非法字符
st, data = post('/api/analyze', {'sequence': '!!!@@@###', 'type': 'dna'})
check('非法字符 → 400 错误', st == 400, 'HTTP %s' % st)

# 超长序列
st, data = post('/api/analyze', {'sequence': 'ATGC' * 20000, 'type': 'dna'})
check('超长序列(80k) → 400 错误', st == 400, 'HTTP %s' % st)

# 不存在的疾病
st, data = get('/api/disease/not-exist')
check('不存在的疾病 → 404', st == 404, 'HTTP %s' % st)

# 比对超长
st, data = post('/api/align', {'seq1': 'ACGT' * 600, 'seq2': 'ACGT' * 600})
check('比对超长(2.4k) → 400 错误', st == 400, 'HTTP %s' % st)

# 单条序列缺失
st, data = post('/api/align', {'seq1': 'ACGT', 'seq2': ''})
check('只给一条序列 → 400', st == 400, 'HTTP %s' % st)

# 极短序列
st, data = post('/api/analyze', {'sequence': 'AT', 'type': 'dna'})
check('极短序列(2bp) 正常返回', st == 200 and data and data.get('ok'), 'HTTP %s' % st)

# 小写 + 换行 + FASTA 头
# 注意：atggtg(6) + catctg(6) + acac(4) = 16 bp
st, data = post('/api/analyze', {
    'sequence': '>test\natggtg\ncatctg\nacac',
    'type': 'dna'
})
check('FASTA 格式 + 小写 正确清洗',
      st == 200 and data and data.get('sequence_length') == 16,
      '%dbp' % (data or {}).get('sequence_length', 0))

# 含 U（RNA）
st, data = post('/api/analyze', {'sequence': 'AUGGUGCAT', 'type': 'dna'})
check('含 U 自动转 T', st == 200 and data and data.get('ok'), 'HTTP %s' % st)

# ============================================================
print()
print('【6】性能')
print('-' * 70)

# 缓存后的疾病详情
# 注意：这里测的是"公网往返 + 客户端开销"，服务器内部实测约 5ms。
# 跨省网络单程 RTT 约 30-60ms，所以阈值放宽到 800ms。
if disease_results:
    t0 = time.time()
    st, data = get('/api/disease/sickle-cell')
    cached_ms = (time.time() - t0) * 1000
    check('疾病详情（缓存）< 800ms', cached_ms < 800, '%.0fms（含网络）' % cached_ms)

    # 服务端自报的耗时才是真实计算耗时
    server_ms = (data or {}).get('elapsed_ms', -1)
    check('服务端计算 < 100ms', 0 <= server_ms < 100, '%.0fms（服务端）' % server_ms)

# 1000bp 比对
t0 = time.time()
st, data = post('/api/align', {
    'seq1': 'ACGT' * 250,
    'seq2': 'ACGT' * 240 + 'TTTT' * 10,
})
align_ms = (time.time() - t0) * 1000
check('1000bp 比对 < 3000ms', align_ms < 3000, '%.0fms' % align_ms)

# ============================================================
print()
print('=' * 70)
print('  结果: %d 通过 / %d 失败' % (passed, failed))
if warnings:
    print('  警告: %d 条' % len(warnings))
    for w in warnings:
        print('    ⚠️  %s' % w)
print('=' * 70)

sys.exit(0 if failed == 0 else 1)
