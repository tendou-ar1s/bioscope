"""
BioScope 遗传风险计算引擎

科学依据：
1. 显性遗传：孟德尔分离定律 P(传给子女) = 1/2
   结合家族史，用贝叶斯定理更新携带概率
2. 隐性遗传：Hardy-Weinberg 平衡
   携带者频率 = 2pq ≈ 2q（q 很小）
   双携带者生育：患病 1/4，携带 1/2，正常 1/4
3. 外显率（penetrance）：携带突变后实际发病的概率
   不同疾病外显率差异巨大，必须单独设定

参考数据来源：
- BRCA1/2 终生乳腺癌风险：JAMA Oncology 2017 大型前瞻研究
  BRCA1 携带者至 80 岁累积风险 72%，BRCA2 69%
  BRCA1/2 卵巢癌风险分别 44%、17%
- Hardy-Weinberg 计算为群体遗传学标准方法
- 各类遗传病发病率取自 OMIM / 中国出生缺陷监测数据
"""

from typing import Dict, List, Optional

import baseline_data

# ============================================================
# 疾病风险模型库
# ============================================================

# 家族关系对应的亲缘系数（coefficient of relationship）
RELATIONSHIP_R = {
    'self': (1.0, '本人'),
    'parent': (0.5, '父母'),
    'sibling': (0.5, '兄弟姐妹'),
    'child': (0.5, '子女'),
    'grandparent': (0.25, '祖父母/外祖父母'),
    'aunt_uncle': (0.25, '叔伯姑舅姨'),
    'half_sibling': (0.25, '同父异母/同母异父的兄弟姐妹'),
    'first_cousin': (0.125, '堂/表兄弟姐妹'),
    'niece_nephew': (0.25, '侄子/外甥'),
}

# ============================================================
# 疾病定义
# ============================================================

DISEASES = [
    # ---------------- 显性遗传 ----------------
    {
        'id': 'brca-breast',
        'omim': '604370',
        'name': '遗传性乳腺癌',
        'gene': 'BRCA1 / BRCA2',
        'inherit': 'AD',          # 常染色体显性
        'base_risk': 12.0,        # 普通女性终生患病风险（%）
        'carrier_risk': 70.0,     # 携带致病突变者的终生风险（BRCA1 72% / BRCA2 69%）
        'population_carrier': 0.0025,  # 人群携带率约 1/400
        'unit': '女性终生患病风险',
        'base_note': '中国女性终生乳腺癌风险约 12%（每 8 人约 1 人）',
        'carrier_note': 'BRCA1 携带者至 80 岁累积风险 72%，BRCA2 为 69%（JAMA Oncology 2017）',
        'advice': [
            '若家族中多人患病或发病年龄 < 50 岁，建议做 BRCA1/2 基因检测',
            '携带者可从 25-30 岁起每年做乳腺 MRI + 钼靶筛查',
            '已生育的高风险女性可与医生讨论预防性措施',
        ],
        'gender': 'female',
    },
    {
        'id': 'familial-hypercholesterolemia',
        'omim': '143890',
        'name': '家族性高胆固醇血症',
        'gene': 'LDLR',
        'inherit': 'AD',
        'base_risk': 1.0,         # 普通人群早发冠心病风险（%）
        'carrier_risk': 50.0,     # 未经治疗的杂合子 50 岁前冠心病风险约 50%
        'population_carrier': 0.004,   # 1/250
        'unit': '早发冠心病风险',
        'base_note': '普通人群 60 岁前发生冠心病约 1%',
        'carrier_note': '杂合子患者未治疗时，男性约 50%、女性约 30% 在 60 岁前发生冠心病',
        'advice': [
            '建议所有一级亲属做血脂检测（总胆固醇 > 7.5 mmol/L 高度提示）',
            '确诊后他汀类药物效果良好，需长期服用',
            '早发现早治疗，可接近普通人群的心血管风险',
        ],
        'gender': 'any',
    },
    {
        'id': 'huntington',
        'omim': '143100',
        'name': '亨廷顿舞蹈病',
        'gene': 'HTT',
        'inherit': 'AD',
        'base_risk': 0.008,       # 人群发病率约 1/10000 ~ 1/20000
        'carrier_risk': 100.0,    # 完全外显
        'population_carrier': 0.00008,
        'unit': '终生发病风险',
        'base_note': '普通人群发病率约 1/10000 至 1/20000',
        'carrier_note': 'HTT 基因 CAG 重复 ≥40 次时几乎 100% 发病（完全外显）',
        'advice': [
            '本病人群罕见，但一旦家族中有患者，遗传概率很高',
            '有家族史者建议做遗传咨询，可考虑症状前基因检测',
            '检测结果对心理冲击大，建议在专业遗传咨询师陪同下进行',
        ],
        'gender': 'any',
    },
    {
        'id': 'achondroplasia',
        'omim': '100800',
        'name': '软骨发育不全',
        'gene': 'FGFR3',
        'inherit': 'AD',
        'base_risk': 0.005,
        'carrier_risk': 100.0,
        'population_carrier': 0.00004,
        'unit': '终生发病风险',
        'base_note': '新生儿发病率约 1/15000 至 1/40000，其中约 80% 为新生突变',
        'carrier_note': 'FGFR3 G380R 突变完全外显，携带即发病',
        'advice': [
            '多数患者父母身高正常（新生突变），再次生育风险较低（约 1-2%）',
            '患者本人若生育，子女有 50% 概率遗传',
            '可通过产前超声在孕中晚期发现',
        ],
        'gender': 'any',
    },
    {
        'id': 'alzheimer-fad',
        'omim': '104300',
        'name': '早发家族性阿尔茨海默病',
        'gene': 'APP / PSEN1 / PSEN2',
        'inherit': 'AD',
        'base_risk': 0.1,
        'carrier_risk': 95.0,
        'population_carrier': 0.0005,
        'unit': '65 岁前发病风险',
        'base_note': '普通人群 65 岁前发病的阿尔茨海默病不足 0.1%',
        'carrier_note': 'APP/PSEN1 致病突变携带者，多在 30-60 岁发病，外显率接近 95%',
        'advice': [
            '仅占所有阿尔茨海默病的不到 1%，但发病年龄早',
            '家族中有多人 60 岁前发病时，建议遗传咨询',
            '散发性（晚发型）痴呆与 APOE ε4 等位基因相关，机制不同',
        ],
        'gender': 'any',
    },

    # ---------------- 隐性遗传 ----------------
    {
        'id': 'sickle-cell',
        'omim': '603903',
        'name': '镰状细胞贫血',
        'gene': 'HBB',
        'inherit': 'AR',
        'base_risk': 0.01,
        'population_carrier': 0.01,
        'carrier_risk': 100.0,
        'unit': '子代患病概率',
        'base_note': '中国汉族人群极为罕见，非洲裔高发（约 1/365）',
        'carrier_note': '双携带者婚配，每胎患病概率 25%，携带概率 50%',
        'advice': [
            '中国人极少见，除非有非洲、地中海或中东血统',
            '携带者通常完全健康，无需治疗',
            '两个携带者生育时，可在产前做基因诊断',
        ],
        'gender': 'any',
    },
    {
        'id': 'pku',
        'omim': '261600',
        'name': '苯丙酮尿症',
        'gene': 'PAH',
        'inherit': 'AR',
        'base_risk': 0.01,             # 1/10000
        'population_carrier': 0.01,    # 2pq ≈ 2 × 0.01 = 1/50
        'carrier_risk': 100.0,
        'unit': '子代患病概率',
        'base_note': '中国发病率约 1/10000 至 1/15000',
        'carrier_note': '人群中约 1/50 是携带者；双携带者每胎患病概率 25%',
        'advice': [
            '中国新生儿筛查必查项目，出生即可检出',
            '确诊后严格低苯丙氨酸饮食，可完全避免智力损害',
            '女性患者孕前需严格控制饮食，避免胎儿损害',
        ],
        'gender': 'any',
    },
    {
        'id': 'thalassemia',
        'omim': '603902',
        'name': '地中海贫血',
        'gene': 'HBB（β 型）',
        'inherit': 'AR',
        'base_risk': 0.01,
        'population_carrier': 0.03,    # 南方高发地区约 3%
        'carrier_risk': 100.0,
        'unit': '子代重型概率',
        'base_note': '中国广东、广西、海南携带率 3-10%，北方较低',
        'carrier_note': '双携带者每胎重型风险 25%，轻型或携带 75%',
        'advice': [
            '南方地区婚前/孕前筛查非常重要（血常规 + 血红蛋白电泳）',
            '两个携带者的夫妇，孕期可通过羊水穿刺做产前诊断',
            '轻型携带者通常只需定期体检，不需特殊治疗',
        ],
        'gender': 'any',
    },
    {
        'id': 'cystic-fibrosis',
        'omim': '219700',
        'name': '囊性纤维化',
        'gene': 'CFTR',
        'inherit': 'AR',
        'base_risk': 0.003,
        'population_carrier': 0.02,    # 白种人 1/25，亚洲人极低
        'carrier_risk': 100.0,
        'unit': '子代患病概率',
        'base_note': '白种人发病率约 1/3000；中国人群极罕见',
        'carrier_note': '白种人约 1/25 为携带者；亚洲人携带率显著更低',
        'advice': [
            '中国人极少见，除非有欧洲血统',
            '若家族中有患者，建议做 CFTR 基因检测',
            '患者需长期呼吸科与消化科随诊',
        ],
        'gender': 'any',
    },

    # ---------------- X 连锁隐性 ----------------
    {
        'id': 'hemophilia-a',
        'omim': '306700',
        'name': '甲型血友病',
        'gene': 'F8',
        'inherit': 'XR',
        'base_risk': 0.02,             # 男性发病率 1/5000
        'population_carrier': 0.0001,
        'carrier_risk': 100.0,
        'unit': '子代（男性）患病概率',
        'base_note': '男性发病率约 1/5000，女性患者极罕见',
        'carrier_note': '女性携带者所生男孩 50% 患病，女孩 50% 为携带者',
        'advice': [
            '本病的特殊之处：男性发病，女性多为携带者',
            '有家族史的孕妇可做产前基因诊断',
            '患者需避免剧烈对抗性运动，出血时及时补充凝血因子',
        ],
        'gender': 'any',
    },
]

DISEASE_MAP = {d['id']: d for d in DISEASES}

# OMIM 索引：用于数据库疾病与基线数据的精确匹配
BASELINE_BY_OMIM = {
    d['omim']: d for d in DISEASES if d.get('omim')
}


# ============================================================
# 核心计算
# ============================================================

def calculate_risk(disease_id: str, family: Dict[str, str]) -> Dict:
    """
    计算遗传风险

    disease_id: 疾病 id
    family: 家族史字典，如
        {
            'self': 'unaffected',
            'parent': 'affected',
            'sibling': 'unaffected',
            'grandparent': 'affected',
            'aunt_uncle': 'unknown',
        }
        值为 'affected' | 'unaffected' | 'unknown'

    返回：风险计算详情
    """
    d = DISEASE_MAP.get(disease_id)
    if not d:
        return {'ok': False, 'error': '未找到该疾病'}

    inherit = d['inherit']

    if inherit == 'AD':
        result = _calc_ad(d, family)
    elif inherit == 'AR':
        result = _calc_ar(d, family)
    elif inherit == 'XR':
        result = _calc_xr(d, family)
    else:
        return {'ok': False, 'error': '不支持的遗传方式'}

    result['disease'] = {
        'id': d['id'],
        'name': d['name'],
        'gene': d['gene'],
        'inherit': inherit,
        'inherit_cn': {
            'AD': '常染色体显性遗传',
            'AR': '常染色体隐性遗传',
            'XR': 'X 连锁隐性遗传',
        }[inherit],
        'unit': d['unit'],
        'advice': d['advice'],
    }
    return result


def _calc_ad(d: Dict, family: Dict[str, str]) -> Dict:
    """
    常染色体显性遗传计算

    模型：
      1. 若本人已患病 → 风险 100%（已发）
      2. 若父母一方患病 → 本人携带概率 = 1/2
      3. 若兄弟姐妹患病但父母未患病 → 可能是新生突变，本人风险接近人群基线
      4. 若多个亲属患病，用 Bayes 更新提高携带概率

    携带后风险 = 人群携带率 × 外显率补偿
    """
    carriers = d['population_carrier']
    carrier_risk_pct = d['carrier_risk']
    base = d['base_risk']

    # 计算本人携带致病突变的概率
    p_carrier = carriers   # 默认按人群基线
    reasons = []

    self_status = family.get('self', 'unknown')
    if self_status == 'affected':
        return {
            'ok': True,
            'final_risk': 100.0,
            'risk_level': 'already_affected',
            'summary': '你已确诊患有该病，本次计算评估的是后代风险',
            'explanation': [
                '你本人已患病，说明携带致病突变。',
                '你的每个子女有 50% 概率遗传该突变。',
            ],
            'detail': {},
        }

    parent_aff = family.get('parent') == 'affected'
    sibling_aff = family.get('sibling') == 'affected'
    gp_aff = family.get('grandparent') == 'affected'
    aunt_aff = family.get('aunt_uncle') == 'affected'

    if parent_aff:
        p_carrier = 0.5
        reasons.append('父母一方患病 → 你遗传该突变的概率为 50%（孟德尔分离定律）')

        # 兄弟姐妹也患病 → 进一步确认来源
        if sibling_aff:
            reasons.append('兄弟姐妹也患病，支持该突变来自父母一方')

    elif sibling_aff and not parent_aff:
        # 兄弟姐妹患病但父母未患病 → 可能是父母一方新生突变或外显不全
        p_carrier = 0.25
        reasons.append(
            '兄弟姐妹患病但父母未患病 → 可能来自父母一方的新生突变或外显不全，'
            '你携带突变的概率约 25%'
        )

    elif gp_aff and not parent_aff:
        # 祖父母患病，父母未发病 → 父母可能是携带者（外显不全）或已过世
        p_carrier = 0.125
        reasons.append(
            '祖父母患病而你父母未发病 → 考虑到外显不全，你携带概率约 12.5%'
        )

    elif aunt_aff:
        p_carrier = 0.0625
        reasons.append('叔伯姑舅姨患病 → 你携带概率约 6.25%')

    else:
        p_carrier = carriers
        reasons.append(
            '未提供患病亲属信息 → 按人群基线估算，携带概率约 %.2f%%'
            % (carriers * 100)
        )

    # 最终风险：携带概率 × 携带者风险，但不低于人群基线
    final = p_carrier * carrier_risk_pct
    final = max(final, base)
    final = min(final, 100.0)

    # 风险等级
    level, level_cn = _risk_level(final, d['base_risk'])

    return {
        'ok': True,
        'final_risk': round(final, 2),
        'risk_level': level,
        'risk_level_cn': level_cn,
        'baseline_risk': base,
        'carrier_probability': round(p_carrier * 100, 2),
        'carrier_risk_if_carrier': carrier_risk_pct,
        'summary': '你的%s约 %.1f%%（普通人群 %.1f%%）' % (d['unit'], final, base),
        'explanation': reasons,
        'detail': {
            'model': '孟德尔分离定律 + 贝叶斯更新',
            'carrier_prob': round(p_carrier * 100, 2),
            'penetrance': carrier_risk_pct,
            'baseline': base,
        },
        'base_note': d['base_note'],
        'carrier_note': d['carrier_note'],
    }


def _calc_ar(d: Dict, family: Dict[str, str]) -> Dict:
    """
    常染色体隐性遗传计算

    模型（Hardy-Weinberg）：
      1. 若本人患病 → 已患病
      2. 若有一个患儿 → 夫妻双方均为携带者，再发风险 1/4 = 25%
      3. 若父母患病 → 本人必为携带者（100%）
      4. 若兄弟姐妹患病 → 本人携带概率 2/3（表型正常者中携带者比例）
      5. 否则按人群携带频率估算

    后代患病风险 = P(本人携带) × P(配偶携带) × 1/4
    """
    q_carrier = d['population_carrier']

    # 本人携带概率
    p_self_carrier = q_carrier
    reasons = []

    self_status = family.get('self', 'unknown')
    if self_status == 'affected':
        return {
            'ok': True,
            'final_risk': 100.0,
            'risk_level': 'already_affected',
            'summary': '你已患病，本次计算评估的是子女风险',
            'explanation': [
                '隐性遗传病患者携带两个致病等位基因。',
                '你的子女至少会获得一个致病等位基因，成为携带者。',
                '若配偶也是携带者，子女患病概率为 50%。',
            ],
            'detail': {},
        }

    parent_aff = family.get('parent') == 'affected'
    sibling_aff = family.get('sibling') == 'affected'

    if parent_aff:
        p_self_carrier = 1.0
        reasons.append('父母一方患病 → 你必然至少携带一个致病等位基因（100%）')

    elif sibling_aff:
        # 表型正常的兄弟姐妹中，2/3 是携带者
        p_self_carrier = 2 / 3
        reasons.append(
            '兄弟姐妹患病而你表型正常 → 在正常的同胞中，携带者比例是 2/3'
        )

    elif family.get('grandparent') == 'affected':
        p_self_carrier = 0.5
        reasons.append('祖父母患病而你父母正常 → 你携带概率约 50%')

    elif family.get('aunt_uncle') == 'affected':
        p_self_carrier = 0.25
        reasons.append('叔伯姑舅姨患病 → 你携带概率约 25%')

    else:
        p_self_carrier = q_carrier
        reasons.append(
            '未提供患病亲属信息 → 按人群携带率估算，约 %.2f%%'
            % (q_carrier * 100)
        )

    # 配偶携带概率（按人群基线）
    p_spouse_carrier = q_carrier

    # 后代患病风险
    final = p_self_carrier * p_spouse_carrier * 0.25 * 100

    # 不低于人群基线
    base = d['base_risk']
    final = max(final, base * 0.01)   # 人群基线本身已是该病发病率
    final = min(final, 50.0)

    level, level_cn = _risk_level(final, base)

    # 计算如果没有家族史时的风险作为对比
    baseline_calc = q_carrier * q_carrier * 0.25 * 100

    return {
        'ok': True,
        'final_risk': round(final, 3),
        'risk_level': level,
        'risk_level_cn': level_cn,
        'baseline_risk': round(baseline_calc, 4),
        'carrier_probability': round(p_self_carrier * 100, 2),
        'carrier_risk_if_carrier': 25.0,
        'summary': '你的%s约 %.3f%%（人群基线 %.4f%%）' % (d['unit'], final, baseline_calc),
        'explanation': reasons + [
            '隐性遗传需要父母双方都是携带者，子女才有 1/4 的患病概率',
            '即使你是携带者，只要配偶不是携带者，子女通常不会患病（只会成为携带者）',
        ],
        'detail': {
            'model': 'Hardy-Weinberg 平衡',
            'self_carrier_prob': round(p_self_carrier * 100, 2),
            'spouse_carrier_prob': round(p_spouse_carrier * 100, 2),
            'offspring_risk_if_both': 25.0,
            'population_carrier_rate': round(q_carrier * 100, 3),
        },
        'base_note': d['base_note'],
        'carrier_note': d['carrier_note'],
    }


def _calc_xr(d: Dict, family: Dict[str, str]) -> Dict:
    """
    X 连锁隐性遗传计算

    模型：
      男性只有一条 X，携带即发病
      女性有两条 X：
        - 母亲是携带者 → 本人携带概率 1/2
        - 父亲患病 → 本人必为携带者（100%）
      后代风险取决于本人性别与配偶基因型
    """
    q_carrier = d['population_carrier']
    base = d['base_risk']

    self_status = family.get('self', 'unknown')
    if self_status == 'affected':
        return {
            'ok': True,
            'final_risk': 100.0,
            'risk_level': 'already_affected',
            'summary': '你已患病，本次计算评估的是子女风险',
            'explanation': [
                'X 连锁隐性遗传病中，男性携带即发病。',
                '你的所有女儿都会成为携带者（从你获得致病 X 染色体）。',
                '你的儿子不会患病（从你获得 Y 染色体）。',
            ],
            'detail': {},
        }

    p_carrier = q_carrier
    reasons = []

    parent_aff = family.get('parent') == 'affected'
    sibling_aff = family.get('sibling') == 'affected'

    if parent_aff:
        p_carrier = 0.5
        reasons.append(
            '父母一方患病 → 母亲若是携带者，子女遗传概率 50%；父亲患病则女儿必为携带者'
        )
    elif sibling_aff:
        p_carrier = 0.5
        reasons.append('兄弟姐妹患病 → 母亲很可能是携带者，你的携带概率约 50%')
    elif family.get('grandparent') == 'affected':
        p_carrier = 0.25
        reasons.append('祖父母患病 → 通过母亲遗传的概率约 25%')
    else:
        reasons.append(
            '未提供患病亲属信息 → 按人群基线估算，携带概率约 %.4f%%'
            % (q_carrier * 100)
        )

    # 假设配偶正常，计算子代风险
    # 若本人是女性携带者：儿子 50% 患病，女儿 50% 携带
    # 若本人是男性（正常）：后代无风险
    final = p_carrier * 0.5 * 100
    final = max(final, base * 0.1)
    final = min(final, 50.0)

    level, level_cn = _risk_level(final, base * 10)

    return {
        'ok': True,
        'final_risk': round(final, 3),
        'risk_level': level,
        'risk_level_cn': level_cn,
        'baseline_risk': base,
        'carrier_probability': round(p_carrier * 100, 2),
        'carrier_risk_if_carrier': 50.0,
        'summary': '你的%s约 %.2f%%' % (d['unit'], final),
        'explanation': reasons + [
            'X 连锁隐性遗传：男性只有一条 X 染色体，携带即发病',
            '女性有两条 X，通常只是携带者，但可能传给儿子',
            '女性携带者的儿子有 50% 概率患病，女儿有 50% 概率成为携带者',
        ],
        'detail': {
            'model': 'X 连锁孟德尔遗传',
            'carrier_prob': round(p_carrier * 100, 3),
            'son_risk_if_carrier': 50.0,
            'population_carrier': round(q_carrier * 100, 4),
        },
        'base_note': d['base_note'],
        'carrier_note': d['carrier_note'],
    }


def _risk_level(risk: float, baseline: float):
    """
    风险等级划分

    关键原则：必须相对「普通人群基线」判断，不能只看绝对值。
    例如乳腺癌普通女性终生风险就是 12%，说成「高风险」会吓到人。
    而亨廷顿病基线只有 0.01%，同样的 12% 才是真正的高风险。

    分级逻辑：
      1. 先看倍数（risk / baseline）
      2. 再看绝对值（避免基线极低时的误判）
    """
    # 基线极低时（< 0.5%），用绝对阈值
    if baseline < 0.5:
        if risk >= 10:
            return 'high', '高风险'
        elif risk >= 2:
            return 'moderate', '中等风险'
        elif risk >= 0.5:
            return 'slightly_elevated', '略高于平均'
        else:
            return 'low', '低风险'

    # 基线本身较高时，用倍数判断
    ratio = risk / baseline if baseline > 0 else 1.0

    if ratio >= 3.0:
        return 'high', '显著高于平均'
    elif ratio >= 1.8:
        return 'moderate', '高于平均'
    elif ratio >= 1.2:
        return 'slightly_elevated', '略高于平均'
    else:
        return 'low', '接近普通人群'


def calculate_disease_risk(disease: Dict, family: Dict[str, str]) -> Dict:
    """
    通用疾病风险计算（适用于数据库里任意疾病）

    匹配优先级：
      1. OMIM ID 精确匹配（最可靠）
      2. 中文名精确匹配
      3. 都没有 → 无基线，只算遗传概率

    注意：不能用基因名匹配！HBB 同时对应镰状细胞贫血和地中海贫血，
    用基因匹配会导致张冠李戴。
    """
    inherit = disease.get('inherit', 'AD')
    name = disease.get('name', '')
    genes = disease.get('genes', [])
    primary = disease.get('primary_gene') or (genes[0] if genes else '')
    omim = str(disease.get('omim', ''))

    # ---- 基线匹配 ----
    baseline = None

    # 优先：按疾病名称匹配（覆盖同病不同亚型，如「成骨不全」有十几个 OMIM 编号）
    bl = baseline_data.get_baseline_by_name(name)
    if bl and bl.get('base_risk', 0) > 0:
        baseline = _build_baseline_entry(disease, bl, omim)
    else:
        # 其次：按 OMIM ID 匹配
        bl = baseline_data.get_baseline(omim)
        if bl and bl.get('base_risk', 0) > 0:
            baseline = _build_baseline_entry(disease, bl, omim)
        else:
            # 最后：旧的 DISEASES（含完整建议文案）
            entry = BASELINE_BY_OMIM.get(omim)
            if not entry:
                for d in DISEASES:
                    if d.get('name') == name:
                        entry = d
                        break
            if entry:
                baseline = entry

    if baseline:
        r = _calc_with_baseline(disease, baseline, family)
        if r.get('ok'):
            return r

    # 无基线：只算遗传概率
    return _calc_generic(disease, family)


def _build_baseline_entry(disease: Dict, bl: Dict, omim: str) -> Dict:
    """把 baseline_data 的条目转成内部格式"""
    name = disease.get('name', '')
    gene = disease.get('primary_gene') or (disease.get('genes') or [''])[0]
    inherit = disease.get('inherit', 'AD')

    return {
        'id': 'omim-' + omim,
        'name': name,
        'gene': gene,
        'inherit': inherit,
        'base_risk': bl.get('base_risk', 0),
        'carrier_risk': bl.get('penetrance', 100.0 if inherit in ('AD', 'XD') else 100.0),
        'population_carrier': bl.get('carrier_rate', 0.01),
        'unit': bl.get('unit', '遗传风险'),
        'base_note': bl.get('note', ''),
        'carrier_note': bl.get('note', ''),
        'advice': [
            f'该病在普通人群中的风险约为 {bl.get("base_risk", 0)}%（{bl.get("unit", "")}）',
            '有家族史者建议前往正规医院遗传咨询门诊',
            '可通过基因检测明确是否携带致病突变',
        ],
    }


def _calc_with_baseline(disease: Dict, baseline: Dict, family: Dict[str, str]) -> Dict:
    """用基线数据计算风险"""
    inherit = baseline.get('inherit', disease.get('inherit', 'AD'))
    name = disease.get('name', '')
    genes = disease.get('genes', [])
    primary = disease.get('primary_gene') or (genes[0] if genes else '')

    base = baseline.get('base_risk', 0)
    carrier_rate = baseline.get('population_carrier', 0.01)
    penetrance = baseline.get('carrier_risk', 100.0)

    reasons = []
    carrier_prob = 0.0

    self_status = family.get('self', 'unknown')
    if self_status == 'affected':
        return {
            'ok': True,
            'final_risk': 100.0,
            'risk_level': 'already_affected',
            'risk_level_cn': '已患病',
            'summary': '你已确诊该病，本次评估的是传给下一代的风险',
            'explanation': [
                '你本人携带致病突变。',
                '你的每个子女有 50% 概率遗传该突变。'
                if inherit in ('AD', 'XD') else
                '你的子女至少会成为携带者；若配偶也携带，子女有 25% 概率患病。',
            ],
            'detail': {'model': '已知患病'},
            'baseline_risk': base,
            'disease': {
                'id': disease['id'], 'omim': disease['omim'], 'name': name,
                'gene': primary, 'genes': genes, 'inherit': inherit,
                'inherit_cn': disease.get('inherit_cn', ''),
                'unit': baseline.get('unit', ''), 'advice': baseline.get('advice', []),
                'has_baseline': True,
            },
        }

    parent_aff = family.get('parent') == 'affected'
    sibling_aff = family.get('sibling') == 'affected'
    gp_aff = family.get('grandparent') == 'affected'
    aunt_aff = family.get('aunt_uncle') == 'affected'

    if inherit in ('AD', 'XD'):
        if parent_aff:
            carrier_prob = 0.5
            reasons.append('父母一方患病 → 你遗传该突变的概率为 50%（孟德尔分离定律）')
        elif sibling_aff:
            carrier_prob = 0.25
            reasons.append('兄弟姐妹患病但父母未患病 → 你携带概率约 25%')
        elif gp_aff:
            carrier_prob = 0.125
            reasons.append('祖父母患病 → 你携带概率约 12.5%')
        elif aunt_aff:
            carrier_prob = 0.0625
            reasons.append('叔伯姑舅姨患病 → 你携带概率约 6.25%')
        else:
            carrier_prob = carrier_rate
            reasons.append('未提供患病亲属信息 → 按人群基线估算')

        final = carrier_prob * penetrance
        reasons.append(
            '这是显性遗传病：携带一个致病拷贝即可能发病，'
            '实际风险还取决于「外显率」（约 %.0f%%）' % penetrance
        )

    elif inherit == 'XR':
        # ---- X 连锁隐性：算法与常染色体隐性不同 ----
        if parent_aff:
            carrier_prob = 0.5
            reasons.append(
                '父母一方患病 → 若母亲是携带者，你（女性）遗传概率 50%；'
                '若父亲患病，女儿必为携带者（100%）'
            )
        elif sibling_aff:
            carrier_prob = 0.5
            reasons.append('兄弟姐妹患病 → 母亲很可能是携带者，你的携带概率约 50%')
        elif gp_aff:
            carrier_prob = 0.25
            reasons.append('祖父母患病 → 通过母亲遗传的概率约 25%')
        elif aunt_aff:
            carrier_prob = 0.125
            reasons.append('叔伯姑舅姨患病 → 你携带概率约 12.5%')
        else:
            carrier_prob = carrier_rate
            reasons.append('未提供患病亲属信息 → 按人群携带率估算（约 %.3f%%）' % (carrier_rate * 100))

        # XR：女性携带者的儿子有 50% 概率患病
        final = carrier_prob * 50.0
        reasons.append('X 连锁隐性遗传：男性只有一条 X 染色体，携带即发病')
        reasons.append('女性携带者的儿子有 50% 概率患病，女儿有 50% 概率成为携带者')

    elif inherit == 'AR':
        # ---- 常染色体隐性 ----
        if parent_aff:
            carrier_prob = 1.0
            reasons.append('父母一方患病 → 你必然携带一个致病等位基因（100%）')
        elif sibling_aff:
            carrier_prob = 2 / 3
            reasons.append('兄弟姐妹患病而你表型正常 → 在正常同胞中携带者占 2/3')
        elif gp_aff:
            carrier_prob = 0.5
            reasons.append('祖父母患病 → 你携带概率约 50%')
        elif aunt_aff:
            carrier_prob = 0.25
            reasons.append('叔伯姑舅姨患病 → 你携带概率约 25%')
        else:
            carrier_prob = carrier_rate
            reasons.append('未提供患病亲属信息 → 按人群携带率估算（约 %.2f%%）' % (carrier_rate * 100))

        # AR：双携带者子女 25% 患病
        final = carrier_prob * carrier_rate * 25
        reasons.append('隐性遗传：只有父母双方都携带致病基因，子女才有 25% 概率患病')
        reasons.append('因此即使你是携带者，只要配偶不携带，子女通常不会患病')

    else:
        carrier_prob = carrier_rate
        final = base
        reasons.append('该病为多因素遗传，按人群基线估算')

    final = max(base * 0.5, min(final, 100.0))

    if final >= 10:
        level, level_cn = 'high', '高风险'
    elif final >= 5:
        level, level_cn = 'moderate', '中等风险'
    elif final >= 1:
        level, level_cn = 'slightly_elevated', '略高于平均'
    else:
        level, level_cn = 'low', '低风险'

    return {
        'ok': True,
        'final_risk': round(final, 3),
        'risk_level': level,
        'risk_level_cn': level_cn,
        'baseline_risk': base,
        'carrier_probability': round(carrier_prob * 100, 2),
        'summary': '你的%s约 %.2f%%（普通人群 %.2f%%）' % (
            baseline.get('unit', '风险'), final, base),
        'explanation': reasons,
        'detail': {
            'model': '孟德尔分离定律',
            'carrier_prob': round(carrier_prob * 100, 2),
            'penetrance': penetrance,
            'baseline': base,
            'has_baseline': True,
        },
        'disease': {
            'id': disease['id'], 'omim': disease['omim'], 'name': name,
            'gene': primary, 'genes': genes, 'inherit': inherit,
            'inherit_cn': disease.get('inherit_cn', ''),
            'unit': baseline.get('unit', ''),
            'advice': baseline.get('advice', []),
            'has_baseline': True,
            'base_note': baseline.get('base_note', ''),
        },
    }


def _calc_generic(disease: Dict, family: Dict[str, str]) -> Dict:
    """
    无基线数据的通用遗传风险计算

    只回答「遗传概率是多少」，不做人群对比。
    """
    inherit = disease.get('inherit', 'AD')
    name = disease.get('name', '')
    genes = disease.get('genes', [])
    primary = disease.get('primary_gene') or (genes[0] if genes else '')
    inherit_cn = disease.get('inherit_cn', '')

    reasons = []
    carrier_prob = 0.0
    final_risk = 0.0

    self_status = family.get('self', 'unknown')
    if self_status == 'affected':
        return {
            'ok': True,
            'final_risk': 100.0,
            'risk_level': 'already_affected',
            'risk_level_cn': '已患病',
            'summary': '你已确诊该病，本次评估的是传给下一代的风险',
            'explanation': [
                '你本人携带致病突变。',
                '你的每个子女有 50% 概率遗传该突变（显性遗传时可能发病）。'
                if inherit == 'AD' else
                '你的子女至少会成为携带者；若配偶也携带，子女有 25% 概率患病。',
            ],
            'detail': {'model': '已知患病'},
            'disease': {
                'id': disease['id'], 'omim': disease['omim'], 'name': name,
                'gene': primary, 'genes': genes, 'inherit': inherit,
                'inherit_cn': inherit_cn, 'unit': '子代风险',
                'advice': [f'建议前往遗传咨询门诊评估 {name} 的生育风险'],
                'has_baseline': False,
            },
            'baseline_risk': None,
        }

    parent_aff = family.get('parent') == 'affected'
    sibling_aff = family.get('sibling') == 'affected'
    gp_aff = family.get('grandparent') == 'affected'
    aunt_aff = family.get('aunt_uncle') == 'affected'

    if inherit in ('AD', 'XD'):
        # 显性遗传：父母一方患病 → 1/2
        if parent_aff:
            carrier_prob = 0.5
            reasons.append('父母一方患病 → 你遗传该突变的概率为 50%（孟德尔分离定律）')
        elif sibling_aff:
            carrier_prob = 0.25
            reasons.append('兄弟姐妹患病但父母未患病 → 可能为新生突变或外显不全，你携带概率约 25%')
        elif gp_aff:
            carrier_prob = 0.125
            reasons.append('祖父母患病 → 你携带概率约 12.5%')
        elif aunt_aff:
            carrier_prob = 0.0625
            reasons.append('叔伯姑舅姨患病 → 你携带概率约 6.25%')
        else:
            carrier_prob = 0.001
            reasons.append(f'未提供患病亲属信息 → {name} 属罕见病，普通人携带概率极低')

        # 显性遗传携带即高概率发病（除非外显率低）
        final_risk = carrier_prob * 100

        reasons.append(
            '这是显性遗传病：携带一个致病拷贝即可能发病，'
            '实际风险还取决于该病的「外显率」'
        )

    elif inherit == 'XR':
        # X 连锁隐性：男性携带即发病，女性多为携带者
        if parent_aff:
            carrier_prob = 0.5
            reasons.append('父母一方患病 → 母亲为携带者时，你遗传概率 50%')
        elif sibling_aff:
            carrier_prob = 0.5
            reasons.append('兄弟姐妹患病 → 母亲很可能是携带者，你携带概率约 50%')
        elif gp_aff:
            carrier_prob = 0.25
            reasons.append('祖父母患病 → 你携带概率约 25%')
        elif aunt_aff:
            carrier_prob = 0.125
            reasons.append('叔伯姑舅姨患病 → 你携带概率约 12.5%')
        else:
            carrier_prob = 0.003
            reasons.append('未提供患病亲属信息 → 该病罕见，携带概率极低')

        # XR 关键：女性携带者的儿子 50% 患病
        final_risk = carrier_prob * 50

        reasons.append('X 连锁隐性遗传：男性只有一条 X 染色体，携带即发病')
        reasons.append('女性携带者的儿子有 50% 概率患病，女儿有 50% 概率成为携带者')

    elif inherit == 'AR':
        # 常染色体隐性
        if parent_aff:
            carrier_prob = 1.0
            reasons.append('父母一方患病 → 你必然携带一个致病等位基因（100%）')
        elif sibling_aff:
            carrier_prob = 2 / 3
            reasons.append('兄弟姐妹患病而你表型正常 → 携带概率约 67%')
        elif gp_aff:
            carrier_prob = 0.5
            reasons.append('祖父母患病 → 你携带概率约 50%')
        elif aunt_aff:
            carrier_prob = 0.25
            reasons.append('叔伯姑舅姨患病 → 你携带概率约 25%')
        else:
            carrier_prob = 0.01
            reasons.append('未提供患病亲属信息 → 该病罕见，携带概率约 1%')

        final_risk = carrier_prob * 0.01 * 0.25 * 100

        reasons.append('隐性遗传：只有父母双方都携带，子女才有 25% 概率患病')
        reasons.append('因此即使你是携带者，只要配偶不携带，子女通常不会患病')

    else:
        carrier_prob = 0.01
        final_risk = 1.0
        reasons.append('该病的遗传方式为多因素或不确定，无法给出精确概率')

    # 风险分级
    if final_risk >= 10:
        level, level_cn = 'high', '高风险'
    elif final_risk >= 5:
        level, level_cn = 'moderate', '中等风险'
    elif final_risk >= 1:
        level, level_cn = 'slightly_elevated', '略高于平均'
    else:
        level, level_cn = 'low', '低风险'

    return {
        'ok': True,
        'final_risk': round(final_risk, 3),
        'risk_level': level,
        'risk_level_cn': level_cn,
        'baseline_risk': None,
        'carrier_probability': round(carrier_prob * 100, 2),
        'summary': '你的遗传风险约 %.2f%%（暂无该病的人群基线数据）' % final_risk,
        'explanation': reasons,
        'detail': {
            'model': '孟德尔分离定律',
            'carrier_prob': round(carrier_prob * 100, 2),
            'has_baseline': False,
        },
        'disease': {
            'id': disease['id'],
            'omim': disease['omim'],
            'name': name,
            'gene': primary,
            'genes': genes,
            'inherit': inherit,
            'inherit_cn': inherit_cn,
            'unit': '遗传风险',
            'advice': [
                f'本工具暂无 {name} 的人群发病率数据，因此只给出遗传概率而非绝对风险',
                '有家族史者建议前往正规医院遗传咨询门诊',
                '可通过基因检测明确是否携带致病突变',
            ],
            'has_baseline': False,
        },
    }


def get_disease_list() -> List[Dict]:
    """疾病列表（用于前端选择）"""
    return [
        {
            'id': d['id'],
            'name': d['name'],
            'gene': d['gene'],
            'inherit': d['inherit'],
            'inherit_cn': {
                'AD': '显性遗传',
                'AR': '隐性遗传',
                'XR': 'X 连锁隐性',
            }[d['inherit']],
            'unit': d['unit'],
            'base_risk': d['base_risk'],
        }
        for d in DISEASES
    ]
