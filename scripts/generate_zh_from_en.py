#!/usr/bin/env python3
"""
从 HPO 英文名生成中文名映射（安全版）

原则：
1. 只对英文名能做**确定性匹配**的才生成中文
2. 用「关键英文词 → 中文」的对应表，不靠 OMIM ID 记忆
3. 匹配不到就保留英文名（宁缺毋滥）

这样保证：显示的中文名与 HPO 官方英文名语义一致。
"""

import json
import re
from pathlib import Path

# ============================================================
# 英文关键词 → 中文（按特异性从高到低匹配）
# 规则：(英文正则, 中文名生成函数或固定值, 别名列表)
# ============================================================

# 疾病类型词（放在后面组合）
DISEASE_TYPE = [
    (r'\bcancer\b|\bcarcinoma\b|\bneoplasm\b|\btumor\b', '癌'),
]

# 直接对照表：英文名中的关键短语 → 标准中文病名
# 只收录语义明确、无歧义的
EXACT = [
    # ---- 明确对应 ----
    (r'^sickle cell anemia', '镰状细胞贫血', ['镰刀型贫血', '镰状细胞病', 'sickle cell', 'SCD', '贫血']),
    (r'^cystic fibrosis$', '囊性纤维化', ['cystic fibrosis', 'CF', '囊性纤维变性']),
    (r'^alzheimer disease$', '阿尔茨海默病', ['老年痴呆', '失智症', 'alzheimer', '痴呆', '记忆力减退']),
    (r'^huntington disease$', '亨廷顿舞蹈病', ['亨廷顿病', 'huntington', '舞蹈症']),
    (r'^phenylketonuria', '苯丙酮尿症', ['PKU', '苯酮尿症', 'phenylketonuria']),
    (r'^achondroplasia', '软骨发育不全', ['侏儒症', 'achondroplasia', '矮小症', '个子矮']),
    (r'^hypercholesterolemia, familial', '家族性高胆固醇血症', ['高胆固醇', 'FH', '高血脂', '胆固醇高']),
    (r'^hemophilia a', '甲型血友病', ['血友病', 'hemophilia', 'A型血友病', '第八因子缺乏', '出血不止']),
    (r'^hemophilia b', '乙型血友病', ['hemophilia B', 'B型血友病', '第九因子缺乏']),
    (r'^thalassemia, beta|beta-thalassemia|^thalassemia$', '地中海贫血', ['地贫', 'thalassemia', '珠蛋白生成障碍性贫血']),
    (r'^glucose-6-phosphate dehydrogenase deficiency|g6pd deficiency', 'G6PD 缺乏症', ['蚕豆病', 'G6PD deficiency', '溶血']),
    (r'^rett syndrome', 'Rett 综合征', ['Rett', '雷特综合征', 'RTT']),
    (r'^marfan syndrome', '马凡综合征', ['Marfan', '马方综合征', '蜘蛛指']),
    (r'^neurofibromatosis, type 1|^neurofibromatosis 1', '1 型神经纤维瘤病', ['NF1', 'neurofibromatosis', '神经纤维瘤']),
    (r'^neurofibromatosis, type 2|^neurofibromatosis 2', '2 型神经纤维瘤病', ['NF2', '听神经瘤']),
    (r'^tuberous sclerosis', '结节性硬化症', ['tuberous sclerosis', 'TSC']),
    (r'^retinoblastoma', '视网膜母细胞瘤', ['retinoblastoma', '眼癌', 'Rb']),
    (r'^adenomatous polyposis coli|^familial adenomatous polyposis', '家族性腺瘤性息肉病', ['FAP', '肠息肉病', '息肉']),
    (r'^lynch syndrome|hereditary nonpolyposis colorectal', '林奇综合征', ['Lynch syndrome', 'HNPCC']),
    (r'^cowden syndrome', '考登综合征', ['Cowden syndrome', '多发性错构瘤综合征']),
    (r'^gorlin syndrome|nevoid basal cell carcinoma', '痣样基底细胞癌综合征', ['Gorlin syndrome']),
    (r'^hypertrophic cardiomyopathy', '肥厚型心肌病', ['HCM', '心肌肥厚', '心肌病']),
    (r'^dilated cardiomyopathy', '扩张型心肌病', ['DCM', '心脏扩大']),
    (r'^brugada syndrome', 'Brugada 综合征', ['Brugada']),
    (r'^long qt syndrome', '长 QT 综合征', ['LQTS', 'QT延长综合征', '心律失常']),
    (r'^arrhythmogenic right ventricular', '致心律失常性右室心肌病', ['ARVC', 'ARVD']),
    (r'^ehlers-danlos syndrome', '埃勒斯-当洛斯综合征', ['Ehlers-Danlos', 'EDS', '皮肤弹性过度']),
    (r'^aortic aneurysm, familial|^aortic aneurysm, abdominal', '家族性主动脉瘤', ['动脉瘤']),
    (r'^hemorrhagic telangiectasia', '遗传性出血性毛细血管扩张症', ['HHT', 'Osler-Weber-Rendu', '鼻出血']),
    (r'^williams syndrome|williams-beuren', 'Williams 综合征', ['威廉姆斯综合征']),
    (r'^hypertension, essential', '原发性高血压', ['高血压', '血压高']),
    (r'^charcot-marie-tooth', '腓骨肌萎缩症', ['CMT', 'Charcot-Marie-Tooth', '遗传性运动感觉神经病']),
    (r'^amyotrophic lateral sclerosis', '肌萎缩侧索硬化', ['ALS', '渐冻症', '运动神经元病', '渐冻人']),
    (r'^parkinson disease', '帕金森病', ['Parkinson', '震颤麻痹', '手抖']),
    (r'^muscular dystrophy, duchenne|duchenne muscular dystrophy', '杜氏肌营养不良', ['DMD', 'Duchenne', '进行性肌营养不良']),
    (r'^muscular dystrophy, becker|becker muscular dystrophy', '贝克肌营养不良', ['BMD', 'Becker']),
    (r'^spinal muscular atrophy', '脊髓性肌萎缩症', ['SMA', '肌无力']),
    (r'^epilepsy', '癫痫', ['epilepsy', '羊癫疯', '羊角风', '抽风']),
    (r'^dravet syndrome', 'Dravet 综合征', ['Dravet', '婴儿严重肌阵挛癫痫']),
    (r'^spinocerebellar ataxia', '脊髓小脑共济失调', ['SCA', '共济失调', '走路不稳']),
    (r'^fragile x syndrome|fragile x mental retardation', '脆性 X 综合征', ['FXS', 'fragile X', '智力障碍']),
    (r'^autism', '自闭症', ['autism', '孤独症', 'ASD', '自闭']),
    (r'^attention deficit-hyperactivity', '注意缺陷多动障碍', ['ADHD', '多动症', '注意力不集中']),
    (r'^dystonia', '肌张力障碍', ['dystonia', '扭转痉挛']),
    (r'^essential tremor', '原发性震颤', ['手抖', '震颤']),
    (r'^diabetes mellitus, noninsulin-dependent|^type 2 diabetes|diabetes mellitus, type 2', '2 型糖尿病', ['type 2 diabetes', 'T2DM', '糖尿病', '血糖高']),
    (r'^maturity-onset diabetes of the young', 'MODY 糖尿病', ['MODY', '青少年发病糖尿病']),
    (r'^glycogen storage disease (i|1)', '糖原贮积病 I 型', ['von Gierke', '低血糖']),
    (r'^glycogen storage disease (ii|2)', '糖原贮积病 II 型', ['庞贝病', 'Pompe disease']),
    (r'^glycogen storage disease (iii|3)', '糖原贮积病 III 型', ['Cori disease']),
    (r'^glycogen storage disease (v|5)', '糖原贮积病 V 型', ['McArdle disease', '运动后肌痛']),
    (r'^maple syrup urine disease', '枫糖尿病', ['MSUD', 'maple syrup urine disease']),
    (r'^homocystinuria', '高胱氨酸尿症', ['homocystinuria']),
    (r'^mucopolysaccharidosis', '黏多糖贮积症', ['MPS', '黏多糖病']),
    (r'^gaucher disease', '戈谢病', ['Gaucher disease', '高雪病', '脾大']),
    (r'^tay-sachs', '泰-萨克斯病', ['Tay-Sachs', '黑蒙性痴呆']),
    (r'^galactosemia', '半乳糖血症', ['galactosemia', '半乳糖不耐受']),
    (r'^phenylketonuria', '苯丙酮尿症', ['PKU']),
    (r'^methylmalonic acidemia', '甲基丙二酸血症', ['MMA']),
    (r'^propionic acidemia', '丙酸血症', ['PA']),
    (r'^glutaric acidemia', '戊二酸血症', ['glutaric acidemia']),
    (r'^isovaleric acidemia', '异戊酸血症', ['isovaleric acidemia']),
    (r'^alkaptonuria', '黑酸尿症', ['alkaptonuria']),
    (r'^porphyria', '卟啉症', ['porphyria', '紫质症', '光敏感']),
    (r'^fanconi anemia', '范可尼贫血', ['Fanconi anemia', 'FA', '骨髓衰竭']),
    (r'^methemoglobinemia', '高铁血红蛋白血症', ['methemoglobinemia', '青紫']),
    (r'^glanzmann thrombasthenia', '血小板无力症', ['Glanzmann']),
    (r'^von willebrand', '血管性血友病', ['VWD', 'von Willebrand', '出血']),
    (r'^antithrombin deficiency', '抗凝血酶缺乏症', ['血栓']),
    (r'^protein c deficiency', '蛋白 C 缺乏症', ['血栓']),
    (r'^spherocytosis', '遗传性球形红细胞增多症', ['溶血性贫血']),
    (r'^hemochromatosis', '血色病', ['铁过载', '铁沉积']),
    (r'^chronic granulomatous disease', '慢性肉芽肿病', ['CGD', '反复感染']),
    (r'^severe combined immunodeficiency', '严重联合免疫缺陷', ['SCID', '泡泡男孩']),
    (r'^hereditary angioedema|angioedema, hereditary', '遗传性血管性水肿', ['HAE', '水肿']),
    (r'^lupus erythematosus, systemic', '系统性红斑狼疮', ['SLE', '红斑狼疮', 'lupus', '狼疮']),
    (r'^rheumatoid arthritis', '类风湿关节炎', ['RA', '类风湿']),
    (r'^digeorge syndrome|22q11', 'DiGeorge 综合征', ['22q11 缺失综合征']),
    (r'^beckwith-wiedemann', 'Beckwith-Wiedemann 综合征', ['BWS', '巨舌巨体']),
    (r'^prader-willi', 'Prader-Willi 综合征', ['PWS', '小胖威利']),
    (r'^angelman syndrome', 'Angelman 综合征', ['天使综合征', '快乐木偶']),
    (r'^alport syndrome', '奥尔波特综合征', ['Alport', '遗传性肾炎', '血尿']),
    (r'^polycystic kidney disease', '多囊肾病', ['PKD', '多囊肾']),
    (r'^nephronophthisis', '肾单位肾痨', ['NPHP']),
    (r'^amyloidosis', '淀粉样变性', ['amyloidosis']),
    (r'^cystinuria', '胱氨酸尿症', ['肾结石']),
    (r'^retinitis pigmentosa', '视网膜色素变性', ['RP', '夜盲症', '夜盲']),
    (r'^choroideremia', '无脉络膜症', ['choroideremia']),
    (r'^macular degeneration', '黄斑变性', ['AMD', '黄斑病变', '视力下降']),
    (r'^aniridia', '无虹膜症', ['aniridia']),
    (r'^leber', '莱伯遗传性视神经病变', ['LHON', 'Leber', '视神经萎缩']),
    (r'^achromatopsia', '全色盲', ['色盲']),
    (r'^nystagmus', '眼球震颤', ['眼震']),
    (r'^keratoconus', '圆锥角膜', ['角膜变形']),
    (r'^cataract', '白内障', ['cataract']),
    (r'^glaucoma', '青光眼', ['glaucoma']),
    (r'^norrie disease', '诺里病', ['失明']),
    (r'^deafness', '先天性耳聋', ['耳聋', '听力损失', '听不见']),
    (r'^otosclerosis', '耳硬化症', ['听力下降']),
    (r'^usher syndrome', 'Usher 综合征', ['遗传性聋盲']),
    (r'^epidermolysis bullosa', '大疱性表皮松解症', ['EB', '蝴蝶宝贝病', '皮肤水泡']),
    (r'^ichthyosis', '鱼鳞病', ['蛇皮癣', '皮肤鳞屑']),
    (r'^keratoderma, palmoplantar', '掌跖角化症', ['手脚皮肤厚']),
    (r'^albinism', '白化病', ['albinism', '白化', '白发白皮肤']),
    (r'^psoriasis', '银屑病', ['牛皮癣']),
    (r'^xeroderma pigmentosum', '着色性干皮病', ['XP', '光敏感']),
    (r'^dyskeratosis congenita', '先天性角化不良', ['DC']),
    (r'^ectodermal dysplasia', '外胚层发育不良', ['无汗']),
    (r'^osteogenesis imperfecta', '成骨不全', ['OI', '脆骨病', '玻璃娃娃', '易骨折']),
    (r'^osteopetrosis', '骨硬化症', ['大理石骨病']),
    (r'^cleidocranial', '锁骨颅骨发育不全', ['CCD']),
    (r'^fibrous dysplasia', '纤维结构不良', ['fibrous dysplasia']),
    (r'^hypochondroplasia', '软骨发育低下', ['hypochondroplasia']),
    (r'^thanatophoric', '致死性发育不良', ['短肢']),
    (r'^mucolipidosis', '黏脂贮积症', ['ML']),
    (r'^arthrogryposis', '关节挛缩', ['arthrogryposis']),
    (r'^ciliary dyskinesia|^kartagener', '原发性纤毛运动障碍', ['PCD', '不动纤毛综合征', '反复咳嗽']),
    (r'^alpha-1-antitrypsin deficiency|antitrypsin deficiency', 'α1-抗胰蛋白酶缺乏症', ['AATD']),
    (r'^emphysema', '遗传性肺气肿', ['肺气肿']),
    (r'^alveolar microlithiasis', '肺泡微石症', []),
    (r'^pancreatitis, hereditary', '遗传性胰腺炎', ['胰腺炎']),
    (r'^celiac disease', '乳糜泻', ['麸质过敏', '麸质不耐受']),
    (r'^inflammatory bowel disease', '炎症性肠病', ['IBD', '克罗恩病', '溃疡性结肠炎']),
    (r'^gilbert syndrome|hyperbilirubinemia', '高胆红素血症', ['Gilbert syndrome', '黄疸']),
    (r'^bardet-biedl', 'Bardet-Biedl 综合征', ['BBS', '肥胖多指']),
    (r'^ataxia-telangiectasia', '共济失调毛细血管扩张症', ['AT']),
    (r'^bloom syndrome', 'Bloom 综合征', []),
    (r'^nijmegen breakage', 'Nijmegen 断裂综合征', ['NBS', '小头畸形']),
    (r'^ellis-van creveld', 'Ellis-van Creveld 综合征', ['EvC', '短肋多指']),
    (r'^roberts syndrome', 'Roberts 综合征', []),
    (r'^meckel syndrome', 'Meckel 综合征', []),
    (r'^multiple myeloma', '多发性骨髓瘤', ['浆细胞瘤']),
    (r'^prostate cancer', '前列腺癌', ['前列腺肿瘤']),
    (r'^lung cancer', '肺癌', ['支气管癌', '肺肿瘤']),
    (r'^colorectal cancer', '结直肠癌', ['大肠癌', '肠癌', '直肠癌']),
    (r'^ovarian cancer', '卵巢癌', ['卵巢肿瘤']),
    (r'^breast cancer|breast-ovarian cancer', '乳腺癌', ['乳癌', '乳腺肿瘤', 'BRCA']),
    (r'^thyroid carcinoma|thyroid cancer', '甲状腺癌', ['甲状腺肿瘤']),
    (r'^hepatocellular carcinoma', '肝细胞癌', ['肝癌', '肝肿瘤']),
    (r'^gastric cancer', '胃癌', ['胃肿瘤']),
    (r'^esophageal cancer', '食管癌', ['食道癌']),
    (r'^pancreatic cancer', '胰腺癌', ['胰脏癌']),
    (r'^progressive external ophthalmoplegia', '进行性眼外肌麻痹', []),
    (r'^myotonic dystrophy', '强直性肌营养不良', ['DM1', '肌肉强直']),
    (r'^spastic paraplegia', '遗传性痉挛性截瘫', ['HSP', '痉挛性截瘫']),
    (r'^leukodystrophy', '脑白质营养不良', ['脑白质病']),
    (r'^canavan disease', '卡纳万病', []),
    (r'^metachromatic leukodystrophy', '异染性脑白质营养不良', ['MLD']),
    (r'^adrenoleukodystrophy', '肾上腺脑白质营养不良', ['ALD']),
    (r'^kallmann', 'Kallmann 综合征', ['嗅觉缺失']),
    (r'^androgen insensitivity', '雄激素不敏感综合征', ['AIS']),
    (r'^vitamin d-dependent rickets|hypophosphatemic rickets', '维生素 D 依赖性佝偻病', ['佝偻病', '软骨病']),
    (r'^hypothyroidism, congenital', '先天性甲状腺功能减退', ['甲减']),
    (r'^catecholaminergic polymorphic ventricular', '儿茶酚胺敏感性多形性室速', ['CPVT', '运动猝死']),
    (r'^short qt syndrome', '短 QT 综合征', []),
    (r'^cardiofaciocutaneous', '心面皮肤综合征', ['CFC']),
    (r'^noonan syndrome', 'Noonan 综合征', ['努南综合征']),
    (r'^costello syndrome', 'Costello 综合征', []),
    (r'^leopard syndrome', 'LEOPARD 综合征', []),
    (r'^treacher collins', 'Treacher Collins 综合征', ['下颌面骨发育不全']),
    (r'^crouzon', 'Crouzon 综合征', ['颅面骨发育不全']),
    (r'^apert syndrome', 'Apert 综合征', ['尖头并指']),
    (r'^pfeiffer', 'Pfeiffer 综合征', []),
    (r'^stickler', 'Stickler 综合征', []),
    (r'^alagille', 'Alagille 综合征', []),
    (r'^wilson disease', '肝豆状核变性', ['Wilson disease', '铜代谢']),
    (r'^hemolytic anemia', '溶血性贫血', ['溶血']),
    (r'^diamond-blackfan', 'Diamond-Blackfan 贫血', ['纯红再障']),
    (r'^dyskeratosis', '先天性角化不良', []),
    (r'^wiskott-aldrich', 'Wiskott-Aldrich 综合征', ['湿疹血小板减少免疫缺陷']),
    (r'^ataxia', '共济失调', ['走路不稳']),

    # ---- 补充：之前缺失的高频病 ----
    (r'^peutz-jeghers', 'Peutz-Jeghers 综合征', ['黑斑息肉综合征']),
    (r'^fructose intolerance', '遗传性果糖不耐受', ['果糖不耐受']),
    (r'^cherubism', '颌骨增大症', []),
    (r'^hematuria, benign familial', '良性家族性血尿', []),
    (r'^pyruvate kinase deficiency', '丙酮酸激酶缺乏症', ['溶血']),
    (r'^anemia, sideroblastic', '铁粒幼细胞性贫血', []),
    (r'^agammaglobulinemia', '无丙种球蛋白血症', ['免疫缺陷']),
    (r'^bronchiectasis', '支气管扩张', []),
    (r'^blepharophimosis', '睑裂狭小综合征', ['BPES']),
    (r'^epiphyseal dysplasia', '骨骺发育不良', []),
    (r'^cardiomyopathy, familial hypertrophic', '肥厚型心肌病', ['HCM', '心肌肥厚']),
    (r'^thrombophilia', '血栓形成倾向', ['易栓症']),
    (r'^factor (vii|v|xi|x|xii|xiii) deficiency', '凝血因子缺乏症', ['出血']),
    (r'^microcephalic osteodysplastic', '小头骨发育不良原始侏儒症', ['MOPD']),
    (r'^smith-lemli-opitz', 'Smith-Lemli-Opitz 综合征', ['SLOS']),
    (r'^anterior segment dysgenesis', '眼前段发育不良', []),
    (r'^bernard-soulier', 'Bernard-Soulier 综合征', ['巨大血小板综合征']),
    (r'^epileptic encephalopathy', '癫痫性脑病', ['癫痫']),
    (r'^osteogenesis imperfecta, type', '成骨不全', ['脆骨病', '玻璃娃娃']),
]

# 需要跳过的（不是遗传病，或语义不明）
SKIP_PATTERNS = [
    r'^breasts? and/or',
    r'^breast-ovarian cancer, familial, susceptibility to, \d',
]


def match_cn(en_name: str):
    """从英文名匹配中文名，返回 (中文名, 别名列表) 或 None"""
    if not en_name:
        return None

    en = en_name.lower().strip()

    # 跳过规则
    for p in SKIP_PATTERNS:
        if re.search(p, en):
            return None

    # 按顺序匹配
    for pattern, zh_name, aliases in EXACT:
        if re.search(pattern, en):
            return (zh_name, aliases)

    return None


def main():
    print('=' * 78)
    print('  从 HPO 英文名生成中文映射')
    print('=' * 78)

    # 读数据库
    db_path = '/opt/bioscope/backend/data/disease_db.json'
    with open(db_path, 'r', encoding='utf-8') as f:
        db = json.load(f)

    matched = 0
    unmatched_samples = []

    for r in db['diseases']:
        en = r.get('name_en') or ''
        result = match_cn(en)
        if result:
            r['name'] = result[0]
            r['aliases'] = result[1]
            r['has_zh'] = True
            matched += 1
        else:
            # 保持原英文名
            r['has_zh'] = False
            if len(unmatched_samples) < 20 and en:
                unmatched_samples.append(en)

    print('  匹配到中文名的疾病: %d / %d' % (matched, len(db['diseases'])))
    print()
    print('  未匹配的英文名示例（保留英文）:')
    for s in unmatched_samples:
        print('    %s' % s[:66])

    # 保存
    with open(db_path, 'w', encoding='utf-8') as f:
        json.dump(db, f, ensure_ascii=False, separators=(',', ':'))

    print()
    print('  已保存: %s' % db_path)

    # 展示匹配到的疾病
    print()
    print('  匹配到的疾病（前 40 个）:')
    n = 0
    for r in db['diseases']:
        if r.get('has_zh'):
            print('    %-9s %-22s %s' % (r['omim'], r['name'][:20], (r['name_en'] or '')[:38]))
            n += 1
            if n >= 40:
                break


if __name__ == '__main__':
    main()
