#!/usr/bin/env python3
"""
同义词映射表

作用：把用户常用说法映射到数据库里的标准名称。

例如用户搜「肌肉萎缩」，但数据库里叫「肌萎缩侧索硬化」——
同义词表把它展开成多个候选词，再逐个搜索。

原则：只收录明确的医学同义关系，不猜测。
"""

# 用户输入 → 数据库里的标准名/关键词（按优先级）
SYNONYMS = {
    # 通俗说法 → 标准名
    '肌肉萎缩': ['肌萎缩', '肌营养不良', '脊髓性肌萎缩'],
    '渐冻症': ['肌萎缩侧索硬化', 'ALS'],
    '渐冻人': ['肌萎缩侧索硬化'],
    '老年痴呆': ['阿尔茨海默', '痴呆'],
    '失智症': ['阿尔茨海默', '痴呆'],
    '神经病': ['神经病', '周围神经'],
    '神经纤维瘤': ['1 型神经纤维瘤病', '2 型神经纤维瘤病', 'neurofibromatosis'],
    '神经纤维瘤病': ['1 型神经纤维瘤病', '2 型神经纤维瘤病', 'neurofibromatosis'],
    '咖啡牛奶斑': ['1 型神经纤维瘤病', 'neurofibromatosis'],
    '红斑狼疮': ['狼疮', 'lupus'],
    '类风湿': ['类风湿关节炎', 'rheumatoid'],
    '精神分裂': ['精神分裂', 'schizophrenia'],
    '脆性X': ['脆性 X', '脆性x', '脆性X综合征', 'fragile x'],
    '脆性': ['脆性 X', '脆性x', 'fragile x'],
    '脆性x综合征': ['脆性 X 综合征', 'fragile x'],
    '蚕豆病': ['G6PD', '葡萄糖-6-磷酸脱氢酶'],
    '血友病': ['血友病', 'hemophilia'],
    '地贫': ['地中海贫血', 'thalassemia'],
    '地中海贫血': ['地中海贫血', 'thalassemia'],
    '紫癜': ['紫癜', 'purpura'],
    '白血病': ['白血病', 'leukemia'],
    '尿毒症': ['肾病', '肾衰竭', 'nephropathy'],
    '肝豆': ['肝豆状核变性', 'wilson'],
    '糖原贮积': ['糖原贮积', 'glycogen storage'],
    '黏多糖': ['黏多糖', 'mucopolysaccharidosis'],
    '马凡': ['马凡', 'marfan'],
    '白化': ['白化', 'albinism'],
    '鱼鳞': ['鱼鳞', 'ichthyosis'],
    '多动症': ['注意缺陷多动障碍', 'ADHD'],
    '自闭症': ['自闭症', '孤独症', 'autism'],
    '孤独症': ['自闭症', '孤独症', 'autism'],
    '侏儒': ['软骨发育不全', 'achondroplasia', '侏儒'],
    '脆骨': ['成骨不全', 'osteogenesis imperfecta'],
    '玻璃娃娃': ['成骨不全'],
    '瓷娃娃': ['成骨不全'],
    '蝴蝶宝贝': ['大疱性表皮松解', 'epidermolysis'],
    '蓝嘴唇': ['肺动脉高压'],
    '不食人间烟火': ['苯丙酮尿症'],
    '熊猫宝宝': ['戈谢病'],
    '企鹅病': ['脊髓小脑共济失调'],
    '瓷娃娃病': ['成骨不全'],
    '睡眠病': ['发作性睡病', 'narcolepsy'],
    '舞蹈症': ['亨廷顿', '舞蹈'],
    '水泡病': ['大疱性表皮松解'],
    '聋盲': ['Usher', '聋盲'],
    '聋哑': ['耳聋', 'deafness'],
    '夜盲': ['视网膜色素变性', '夜盲'],
    '色盲': ['色盲', 'achromatopsia'],
    '青光眼': ['青光眼', 'glaucoma'],
    '白内障': ['白内障', 'cataract'],
    '高血压': ['高血压', 'hypertension'],
    '糖尿病': ['2 型糖尿病', '糖尿病', 'diabetes'],
    '高血脂': ['高胆固醇', 'hypercholesterolemia', '高脂'],
    '高胆固醇': ['高胆固醇', 'hypercholesterolemia'],
    '肥胖': ['肥胖', 'obesity'],
    '贫血': ['贫血', 'anemia'],
    '甲减': ['甲状腺功能减退', 'hypothyroidism'],
    '甲亢': ['甲状腺功能亢进', 'hyperthyroidism'],
    '地中海热': ['家族性地中海热', 'familial mediterranean fever'],
    '心脏病': ['心肌病', 'cardiomyopathy'],
    '心衰': ['心力衰竭', 'heart failure'],
    '猝死': ['长 QT', 'Brugada', '心律失常'],
    '中风': ['脑卒中', 'stroke'],
    '癫痫': ['癫痫', 'epilepsy'],
    '抽风': ['癫痫'],
    '羊癫疯': ['癫痫'],
    '偏头痛': ['偏头痛', 'migraine'],
    '手抖': ['震颤', 'tremor', '帕金森'],
    '走路不稳': ['共济失调', 'ataxia'],
    '黄疸': ['高胆红素血症', 'gilbert'],
    '肾结石': ['胱氨酸尿症', '高草酸尿', '结石'],
    '多囊肾': ['多囊肾病', 'polycystic kidney'],
    '尿血': ['血尿', '奥尔波特'],
    '地中海贫血症': ['地中海贫血'],
    '地中海': ['地中海贫血', '家族性地中海热'],
    '乙肝': ['乙型肝炎'],
    '丙肝': ['丙型肝炎'],
    '近视': ['近视', 'myopia'],
    '耳聋': ['耳聋', 'deafness', '听力'],
    '肿瘤': ['肿瘤', '癌', 'neoplasm'],
    '癌症': ['癌', 'cancer'],
    '瘤': ['瘤', 'tumor'],
}


def expand(query: str):
    """
    展开同义词

    返回：[原词, 同义词1, 同义词2, ...]
    """
    if not query:
        return []

    q = query.strip().lower()
    out = [query.strip()]

    # 精确匹配
    if q in SYNONYMS:
        out.extend(SYNONYMS[q])
    else:
        # 包含匹配（用户输入更长时）
        for key, vals in SYNONYMS.items():
            if key in q or q in key:
                out.extend(vals)

    # 去重保序
    seen = set()
    result = []
    for x in out:
        xl = x.lower()
        if xl not in seen:
            seen.add(xl)
            result.append(x)

    return result
