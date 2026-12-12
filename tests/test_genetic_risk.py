"""
遗传风险计算的正确性验证

每个测试用例都有明确的遗传学标准答案：
1. 显性遗传：父母患病 → 子女 50%
2. 隐性遗传：双携带者 → 子代 25%
3. 隐性遗传：一个患儿后，再发风险 25%
4. X 连锁：女性携带者 → 儿子 50%
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / 'backend'))

import genetic_risk as gr

passed = 0
failed = 0


def check(name, actual, expected, tol=0.01):
    global passed, failed
    ok = abs(actual - expected) <= tol
    if ok:
        passed += 1
        print('  ✅ %s  实际=%.3f  预期=%.3f' % (name, actual, expected))
    else:
        failed += 1
        print('  ❌ %s  实际=%.3f  预期=%.3f  差=%.3f' % (name, actual, expected, abs(actual - expected)))


print('=' * 70)
print('  遗传风险计算正确性验证')
print('=' * 70)
print()

# ============================================================
print('【1】常染色体显性遗传（亨廷顿病，完全外显）')
print('-' * 70)

# 父母一方患病 → 本人携带概率 50%，携带即发病 → 风险 50%
r = gr.calculate_risk('huntington', {'parent': 'affected'})
check('父母一方患病 → 携带概率 50%',
      r['detail']['carrier_prob'], 50.0, tol=0.1)
check('携带即发病 → 风险 50%', r['final_risk'], 50.0, tol=0.5)

# 无家族史 → 人群基线
r = gr.calculate_risk('huntington', {})
check('无家族史 → 接近人群基线 0.008%', r['final_risk'], 0.008, tol=0.005)

# 兄弟姐妹患病但父母未患病
r = gr.calculate_risk('huntington', {'sibling': 'affected'})
check('同胞患病父母正常 → 携带概率 25%',
      r['detail']['carrier_prob'], 25.0, tol=0.1)

# 祖父母患病
r = gr.calculate_risk('huntington', {'grandparent': 'affected'})
check('祖父母患病 → 携带概率 12.5%',
      r['detail']['carrier_prob'], 12.5, tol=0.1)

print()

# ============================================================
print('【2】常染色体隐性遗传（苯丙酮尿症）')
print('-' * 70)

# 有一个患儿 → 双亲均为携带者 → 再发风险 25%
# 这里的语义：sibling affected 表示已有患病的孩子
r = gr.calculate_risk('pku', {'sibling': 'affected'})
check('已有患儿 → 本人（正常同胞）携带概率 2/3',
      r['detail']['self_carrier_prob'], 66.67, tol=0.1)

# 双携带者后代风险应为 25%，但这里算的是"本人后代风险"
# 本人携带 2/3，配偶按人群 1%，子代风险 = 2/3 × 0.01 × 0.25 = 0.1667%
expected = (2/3) * 0.01 * 0.25 * 100
check('已有患儿 → 本人子代患病风险', r['final_risk'], expected, tol=0.01)

# 父母一方患病 → 本人必为携带者 100%
r = gr.calculate_risk('pku', {'parent': 'affected'})
check('父母一方患病 → 本人携带 100%',
      r['detail']['self_carrier_prob'], 100.0, tol=0.1)

# 本人携带 100%，配偶 1%，子代 = 1 × 0.01 × 0.25 = 0.25%
expected = 1.0 * 0.01 * 0.25 * 100
check('父母患病 → 子代风险 0.25%', r['final_risk'], expected, tol=0.01)

print()

# ============================================================
print('【3】X 连锁隐性遗传（甲型血友病）')
print('-' * 70)

# 父母一方患病 → 携带概率 50%
r = gr.calculate_risk('hemophilia-a', {'parent': 'affected'})
check('父母一方患病 → 携带概率 50%',
      r['detail']['carrier_prob'], 50.0, tol=0.1)

# 携带者儿子患病风险 50% → 综合 = 0.5 × 0.5 = 25%
check('综合子代风险 25%', r['final_risk'], 25.0, tol=0.5)

print()

# ============================================================
print('【4】显性遗传：乳腺癌（外显率 70%）')
print('-' * 70)

# 父母一方患病 → 携带 50%，携带者风险 70% → 35%
r = gr.calculate_risk('brca-breast', {'parent': 'affected'})
check('父母患病 → 携带概率 50%',
      r['detail']['carrier_prob'], 50.0, tol=0.1)
check('携带概率 × 外显率 = 35%', r['final_risk'], 35.0, tol=0.5)

# 无家族史 → 不低于人群基线 12%
r = gr.calculate_risk('brca-breast', {})
check('无家族史 → 不低于人群基线 12%', r['final_risk'], 12.0, tol=0.5)

print()

# ============================================================
print('【5】边界与一致性')
print('-' * 70)

# 已患病
for did in ['huntington', 'pku', 'hemophilia-a']:
    r = gr.calculate_risk(did, {'self': 'affected'})
    ok = r['final_risk'] == 100.0 and r['risk_level'] == 'already_affected'
    if ok:
        passed += 1
        print('  ✅ %s 本人患病 → 正确识别' % did)
    else:
        failed += 1
        print('  ❌ %s 本人患病处理错误' % did)

# 所有疾病都能计算
for d in gr.get_disease_list():
    r = gr.calculate_risk(d['id'], {})
    if r.get('ok'):
        passed += 1
        print('  ✅ %-14s 风险 %.3f%%  等级 %s' % (
            d['name'], r['final_risk'], r.get('risk_level_cn', '?')))
    else:
        failed += 1
        print('  ❌ %-14s 计算失败' % d['name'])

# 风险不应超过 100%
print()
over = []
for d in gr.get_disease_list():
    for scenario in [{}, {'parent': 'affected'}, {'sibling': 'affected'},
                     {'parent': 'affected', 'sibling': 'affected'},
                     {'grandparent': 'affected'}]:
        r = gr.calculate_risk(d['id'], scenario)
        if r.get('ok') and r['final_risk'] > 100:
            over.append((d['name'], scenario, r['final_risk']))

if over:
    failed += 1
    print('  ❌ 有 %d 种组合风险超过 100%%' % len(over))
    for o in over:
        print('     %s %s → %.1f%%' % o)
else:
    passed += 1
    print('  ✅ 所有组合风险均 ≤ 100%%')

# 风险应为非负
neg = []
for d in gr.get_disease_list():
    r = gr.calculate_risk(d['id'], {})
    if r.get('ok') and r['final_risk'] < 0:
        neg.append(d['name'])
if neg:
    failed += 1
    print('  ❌ 有负风险: %s' % neg)
else:
    passed += 1
    print('  ✅ 所有风险值非负')

print()
print('=' * 70)
print('  结果: %d 通过 / %d 失败' % (passed, failed))
print('=' * 70)

sys.exit(0 if failed == 0 else 1)
