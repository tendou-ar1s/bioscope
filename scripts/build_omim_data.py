#!/usr/bin/env python3
"""
从 HPO genes_to_phenotype.txt 构建疾病数据库

输入格式（制表符分隔）：
  ncbi_gene_id  gene_symbol  hpo_id  hpo_name  frequency  disease_id
  10            NAT2         HP:0000007  Autosomal recessive inheritance  -  OMIM:243400

关键信息：
  - disease_id: OMIM:xxxxx 形式的疾病编号
  - hpo_id: 遗传方式术语
      HP:0000006 = 常染色体显性
      HP:0000007 = 常染色体隐性
      HP:3000001 = X 连锁显性
      HP:0001419 = X 连锁隐性

输出：diseases_omim.json
  - 疾病列表（OMIM ID → 基因，遗传方式）
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

IN_FILE = sys.argv[1] if len(sys.argv) > 1 else '/tmp/hpo_genes.txt'
OUT_FILE = sys.argv[2] if len(sys.argv) > 2 else 'omim_diseases.json'

# 遗传方式映射
HPO_INHERITANCE = {
    'HP:0000006': 'AD',   # Autosomal dominant
    'HP:0000007': 'AR',   # Autosomal recessive
    'HP:0001417': 'XL',   # X-linked
    'HP:0001419': 'XR',   # X-linked recessive
    'HP:0001423': 'XD',   # X-linked dominant
    'HP:0010985': 'GD',   # Gonosomal dominant
    'HP:0003745': 'SAB',  # Sporadic
    'HP:0003743': 'GM',   # Genetic anticipation
    'HP:0012275': 'Mi',   # Multifactorial
    'HP:0001428': 'SMu',  # Somatic mutation
    'HP:0001426': 'Mu',   # Multifactorial
}

print('读取 %s ...' % IN_FILE)

# disease_id → {genes: set, inheritance: set}
diseases = defaultdict(lambda: {'genes': set(), 'inherit': set()})

total = 0
with open(IN_FILE, 'r', encoding='utf-8', errors='replace') as f:
    header = f.readline()
    for line in f:
        total += 1
        parts = line.rstrip('\n').split('\t')
        if len(parts) < 6:
            continue
        gene_id, gene_sym, hpo_id, hpo_name, freq, disease_id = parts[:6]

        if not disease_id.startswith('OMIM:'):
            continue

        d = diseases[disease_id]
        if gene_sym and gene_sym != '-':
            d['genes'].add(gene_sym)

        inh = HPO_INHERITANCE.get(hpo_id)
        if inh:
            d['inherit'].add(inh)

print('读取完成：%d 行，%d 个 OMIM 疾病' % (total, len(diseases)))

# 转换为列表
result = []
for dis_id, info in diseases.items():
    genes = sorted(info['genes'])
    inherit = sorted(info['inherit'])

    # 确定主遗传方式（优先级：AD > AR > XR > XL > 其他）
    priority = ['AD', 'AR', 'XR', 'XL', 'XD', 'GM', 'Mi', 'Mu', 'SAB', 'GD', 'SMu']
    main_inherit = None
    for p in priority:
        if p in inherit:
            main_inherit = p
            break

    result.append({
        'omim_id': dis_id.replace('OMIM:', ''),
        'genes': genes,
        'inherit': main_inherit,
        'inherit_all': inherit,
    })

# 只保留有基因且遗传方式明确的
result = [r for r in result if r['genes'] and r['inherit']]

print('有效疾病（有基因 + 有遗传方式）：%d' % len(result))

# 统计
from collections import Counter
ic = Counter(r['inherit'] for r in result)
print('遗传方式分布：')
for k, v in ic.most_common():
    print('  %s: %d' % (k, v))

# 保存
out = Path(OUT_FILE)
with open(out, 'w', encoding='utf-8') as f:
    json.dump({
        'source': 'HPO genes_to_phenotype.txt (purl.obolibrary.org/obo/hp/hpoa/)',
        'license': 'CC BY 4.0',
        'total_diseases': len(result),
        'diseases': result,
    }, f, ensure_ascii=False, separators=(',', ':'))

size_kb = out.stat().st_size / 1024
print('已保存 %s (%.0f KB)' % (out, size_kb))
