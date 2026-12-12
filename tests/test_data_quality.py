"""
BioScope 数据一致性与正确性深度检查

重点验证：
1. 疾病数据的内部一致性（遗传方式 vs 描述是否矛盾）
2. 蛋白长度是否符合 UniProt 权威数据
3. 通俗解读里有没有技术黑话
4. 渲染边界情况（极短/超长序列）
"""

import sys
import json
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / 'backend'))

import diseases
import bio_core

BASE = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:5001'

passed = 0
failed = 0
issues = []


def ok(msg):
    global passed
    passed += 1
    print('  ✅ ' + msg)


def bad(msg):
    global failed
    failed += 1
    issues.append(msg)
    print('  ❌ ' + msg)


def warn(msg):
    issues.append('[警告] ' + msg)
    print('  ⚠️  ' + msg)


print('=' * 72)
print('  BioScope 深度一致性检查')
print('=' * 72)
print()

# ============================================================
print('【1】疾病数据结构完整性')
print('-' * 72)

REQUIRED = ['id', 'name', 'alias', 'gene', 'gene_full', 'ncbi_id',
            'chromosome', 'inheritance', 'population', 'plain', 'technical', 'tags']

for d in diseases.DISEASES:
    missing = [k for k in REQUIRED if not d.get(k)]
    if missing:
        bad('%s 缺少字段: %s' % (d['name'], ', '.join(missing)))
    else:
        ok('%s 字段完整' % d['name'])

# 检查 id 唯一性
ids = [d['id'] for d in diseases.DISEASES]
if len(ids) != len(set(ids)):
    bad('疾病 id 有重复')
else:
    ok('疾病 id 全部唯一')

# 检查 plain 文本长度（科普内容要够充实）
print()
print('【2】通俗解读质量')
print('-' * 72)

for d in diseases.DISEASES:
    plain = d['plain']
    n = len(plain)
    if n < 150:
        warn('%s 的通俗解读偏短（%d 字）' % (d['name'], n))
    elif n > 800:
        warn('%s 的通俗解读偏长（%d 字），可能影响阅读' % (d['name'], n))
    else:
        ok('%s 通俗解读 %d 字' % (d['name'], n))

# 检查技术黑话
print()
print('【3】科普文本是否混入专业黑话')
print('-' * 72)

JARGON = ['ORF', 'RSCU', 'GC-skew', 'CDS', 'UTR', 'SNP', 'indel', 'k-mer']
jargon_found = False
for d in diseases.DISEASES:
    plain = d['plain']
    found = [j for j in JARGON if j in plain]
    if found:
        jargon_found = True
        bad('%s 的通俗解读含术语: %s' % (d['name'], ', '.join(found)))

if not jargon_found:
    ok('全部 %d 个疾病的通俗解读无专业术语泄漏' % len(diseases.DISEASES))

# ============================================================
print()
print('【4】蛋白长度与 UniProt 权威数据比对')
print('-' * 72)

# UniProt 官方蛋白长度（人工核实的权威值）
UNIPROT_AA = {
    'HBB': 147,     # P68871
    'CFTR': 1480,   # P13569
    'PAH': 452,     # P00439
    'APP': 770,     # P05067 (APP770 isoform)
    'HTT': 3143,    # P42858 (3144 含 Met 起始有争议，用 3143/3144 均可)
    'BRCA1': 1863,  # P38398
    'LDLR': 860,    # P01130
    'F8': 2351,     # P00451
    'FGFR3': 806,   # P22607
}


def get(path, timeout=120):
    try:
        req = urllib.request.Request(BASE + path, headers={'User-Agent': 'BioScope-test'})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode('utf-8'))
    except Exception as e:
        return {'error': str(e)}


checked_genes = set()
for d in diseases.DISEASES:
    gene = d['gene']
    if gene in checked_genes:
        continue
    checked_genes.add(gene)

    data = get('/api/disease/' + d['id'])
    if data.get('error'):
        bad('%s 获取失败: %s' % (gene, data['error']))
        continue

    lorf = data.get('longest_orf') or {}
    aa = lorf.get('length_aa', 0)
    expected = UNIPROT_AA.get(gene)

    seq_len = data.get('sequence_length', 0)
    note = data.get('sequence_source', {}).get('accession', '?')

    if expected is None:
        warn('%s 无参照数据' % gene)
    elif aa == expected:
        ok('%s: %daa（与 UniProt 一致） [%s, %dbp]' % (gene, aa, note, seq_len))
    elif abs(aa - expected) <= 3:
        ok('%s: %daa（与 UniProt %daa 相差 ≤3，属 isoform 差异）' % (gene, aa, expected))
    else:
        bad('%s: %daa，但 UniProt 是 %daa（差 %d）' % (gene, aa, expected, abs(aa - expected)))

# ============================================================
print()
print('【5】遗传方式与描述一致性')
print('-' * 72)

for d in diseases.DISEASES:
    inh = d['inheritance']
    plain = d['plain']
    technical = json.dumps(d['technical'], ensure_ascii=False)

    # 显性遗传不应描述"携带者不发病"
    if '显性' in inh and '携带者' in plain and '不发病' in plain:
        warn('%s 是显性遗传，但描述里提到「携带者不发病」，可能矛盾' % d['name'])
    else:
        ok('%s 遗传方式描述一致（%s）' % (d['name'], inh[:12]))

# ============================================================
print()
print('【6】渲染边界：极简序列')
print('-' * 72)

base = BASE


def post(path, body, timeout=60):
    try:
        data = json.dumps(body).encode('utf-8')
        req = urllib.request.Request(
            base + path, data=data,
            headers={'Content-Type': 'application/json'}, method='POST')
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        return {'http_error': e.code}
    except Exception as e:
        return {'error': str(e)}


# 单碱基
r = post('/api/analyze', {'sequence': 'A', 'type': 'dna'})
if r.get('http_error') or r.get('error'):
    warn('单碱基序列被拒绝（可接受，但前端应给出友好提示）')
elif r.get('ok'):
    ok('单碱基序列正常返回（GC=%s）' % r['basic']['gc_content'])

# 全 A（GC=0）
r = post('/api/analyze', {'sequence': 'A' * 100, 'type': 'dna'})
if r.get('ok') and r['basic']['gc_content'] == 0:
    ok('全 A 序列 GC=0 正确')
else:
    bad('全 A 序列处理异常')

# 全 N
r = post('/api/analyze', {'sequence': 'N' * 100, 'type': 'dna'})
if r.get('ok'):
    ok('全 N 序列正常处理')
else:
    warn('全 N 序列处理异常')

# 含小写混合
r = post('/api/analyze', {'sequence': 'atGgCcTtAa', 'type': 'dna'})
if r.get('ok') and r['sequence_length'] == 10:
    ok('大小写混合正确清洗')
else:
    bad('大小写混合处理异常')

# ============================================================
print()
print('【7】前端渲染所需字段齐备')
print('-' * 72)

FIELDS_NEEDED = ['disease', 'sequence_source', 'sequence_length',
                 'sequence_preview', 'basic', 'longest_orf', 'insights']

data = get('/api/disease/sickle-cell')
missing = [f for f in FIELDS_NEEDED if not data.get(f)]
if missing:
    bad('疾病详情缺少前端所需字段: %s' % ', '.join(missing))
else:
    ok('疾病详情包含全部前端所需字段（%d 个）' % len(FIELDS_NEEDED))

# insights 结构检查
insights = data.get('insights', [])
bad_insights = [i for i in insights if not all(k in i for k in ['icon', 'title', 'text'])]
if bad_insights:
    bad('%d 条洞察缺少 icon/title/text 字段' % len(bad_insights))
else:
    ok('%d 条洞察结构完整' % len(insights))

# 检查 insight icon 是否在前端有对应样式
VALID_ICONS = {'length', 'gc', 'protein', 'mutation', 'inherit'}
unknown = set(i['icon'] for i in insights) - VALID_ICONS
if unknown:
    warn('洞察 icon 未在 CSS 中定义样式: %s' % unknown)
else:
    ok('洞察 icon 全部有对应样式')

# ============================================================
print()
print('=' * 72)
print('  结果: %d 通过 / %d 失败' % (passed, failed))
if issues:
    print('  记录问题 %d 条:' % len(issues))
    for i in issues:
        print('    ' + i)
print('=' * 72)

sys.exit(0 if failed == 0 else 1)
