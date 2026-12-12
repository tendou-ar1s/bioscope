#!/usr/bin/env python3
"""测试疾病模糊搜索"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / 'backend'))

import disease_db

print('=' * 70)
print('  疾病数据库与搜索测试')
print('=' * 70)

stats = disease_db.get_stats()
print()
print('数据库统计：')
print('  疾病总数: %d' % stats['total'])
print('  有中文名: %d' % stats['zh_count'])
print('  遗传方式: %s' % stats['inheritance'])

print()
print('=' * 70)
print('  搜索测试')
print('=' * 70)

cases = [
    # (查询词, 期望首选结果包含的关键词, 说明)
    ('老年痴呆', '阿尔茨海默', '通俗别名'),
    ('痴呆', '阿尔茨海默', '部分匹配'),
    ('镰刀', '镰状细胞', '俗称'),
    ('地中海贫血', '地中海贫血', '标准名'),
    ('地贫', '地中海贫血', '简称'),
    ('血友病', '血友病', '标准名'),
    ('蚕豆病', 'G6PD', '俗称'),
    ('渐冻症', '肌萎缩侧索硬化', '俗称'),
    ('帕金森', '帕金森', '标准名'),
    ('侏儒', '软骨发育不全', '俗称'),
    ('脆骨病', '成骨不全', '俗称'),
    ('玻璃娃娃', '成骨不全', '俗称'),
    ('BRCA1', '乳腺癌', '基因名'),
    ('CFTR', '囊性纤维化', '基因名'),
    ('PKU', '苯丙酮尿症', '英文缩写'),
    ('亨廷顿', '亨廷顿', '标准名'),
    ('糖尿病', '糖尿病', '标准名'),
    ('高血压', '高血压', '标准名'),
    ('乳腺癌', '乳腺癌', '标准名'),
    ('自闭症', '自闭症', '标准名'),
    ('孤独症', '自闭症', '别名'),
    ('多动症', '注意缺陷', '俗称'),
    ('Rett', 'Rett', '英文'),
    ('马凡', '马凡', '标准名'),
    ('白化病', '白化', '标准名'),
    ('breast', '乳腺癌', '英文关键词'),
    ('alzheimer', '阿尔茨海默', '英文'),
]

ok = 0
fail = 0
for query, expect, note in cases:
    results = disease_db.search(query, limit=5)
    if not results:
        print('  ❌ %-12s (%s) 无结果' % (query, note))
        fail += 1
        continue

    top = results[0]
    matched = expect.lower() in top['name'].lower() or expect.lower() in (top.get('name_en') or '').lower()

    # 检查前 5 个里有没有
    in_top5 = any(expect.lower() in r['name'].lower() or expect.lower() in (r.get('name_en') or '').lower()
                  for r in results)

    if matched:
        print('  ✅ %-12s (%s) → %s [%s]' % (
            query, note, top['name'][:26], ','.join(top['genes'][:1])))
        ok += 1
    elif in_top5:
        print('  ⚠️  %-12s (%s) → 首选是 %s，但前5有 %s' % (
            query, note, top['name'][:20], expect))
        ok += 0.5
    else:
        print('  ❌ %-12s (%s) → %s（期望含 %s）' % (
            query, note, top['name'][:24], expect))
        fail += 1

print()
print('=' * 70)
print('  结果: %d 通过 / %d 失败' % (ok, fail))
print('=' * 70)

# 展示几个搜索的完整结果
print()
print('=== 搜索「老年痴呆」的完整结果 ===')
for i, r in enumerate(disease_db.search('老年痴呆', 5), 1):
    print('  %d. %-24s %-8s %s' % (i, r['name'], ','.join(r['genes'][:2]), r['inherit_cn']))

print()
print('=== 搜索「血」的完整结果（模糊） ===')
for i, r in enumerate(disease_db.search('血', 8), 1):
    print('  %d. %-24s %-8s %s' % (i, r['name'], ','.join(r['genes'][:2]), r['inherit_cn']))
