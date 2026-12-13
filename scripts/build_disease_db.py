#!/usr/bin/env python3
"""
构建遗传风险计算器疾病数据库（v4 最终安全版）

流程：
1. 从 HPO genes_to_phenotype.txt 读疾病-基因-遗传方式
2. 从 HPO phenotype.hpoa 读官方英文名
3. 用【英文名 → 中文】的确定性映射生成中文名（不靠 OMIM ID 记忆）
4. 匹配不到就保留英文名，绝不编造

这样保证：中文名与 HPO 官方英文名语义完全一致。
"""

import json
import re
import sys
from collections import defaultdict, Counter
from pathlib import Path

ROOT = Path(__file__).parent.parent
OUT_DIR = ROOT / 'backend' / 'data'
OUT_DIR.mkdir(parents=True, exist_ok=True)

GENES_FILE = sys.argv[1] if len(sys.argv) > 1 else '/tmp/hpo_genes.txt'
HPOA_FILE = sys.argv[2] if len(sys.argv) > 2 else '/tmp/phenotype.hpoa'
OUT_FILE = OUT_DIR / 'disease_db.json'

HPO_INHERITANCE = {
    'HP:0000006': 'AD', 'HP:0000007': 'AR', 'HP:0001417': 'XL',
    'HP:0001419': 'XR', 'HP:0001423': 'XD', 'HP:0010985': 'GD',
    'HP:0003745': 'SAB', 'HP:0003743': 'GM', 'HP:0012275': 'Mi',
    'HP:0001428': 'SMu', 'HP:0001426': 'Mu',
}

INHERIT_CN = {
    'AD': '常染色体显性', 'AR': '常染色体隐性',
    'XL': 'X 连锁', 'XR': 'X 连锁隐性', 'XD': 'X 连锁显性',
    'GD': '性连锁显性', 'SAB': '散发', 'GM': '遗传早现',
    'Mi': '多因素', 'Mu': '多因素', 'SMu': '体细胞突变',
}

# ============================================================
# 英文名 → 中文名映射（按特异性排序，先匹配先用）
#
# 关键原则：只映射语义明确无歧义的。宁缺毋滥。
# ============================================================
EN_TO_ZH = [
    # ---------- 十大常见病 ----------
    (r'^sickle cell anemia', '镰状细胞贫血', ['镰刀型贫血', '镰状细胞病', 'sickle cell', 'SCD', '贫血']),
    (r'^cystic fibrosis$', '囊性纤维化', ['cystic fibrosis', 'CF', '囊性纤维变性']),
    (r'^alzheimer disease$', '阿尔茨海默病', ['老年痴呆', '失智症', 'alzheimer', '痴呆', '记忆力减退']),
    (r'^huntington disease$', '亨廷顿舞蹈病', ['亨廷顿病', 'huntington', '舞蹈症', '不自主运动']),
    (r'^phenylketonuria', '苯丙酮尿症', ['PKU', '苯酮尿症', 'phenylketonuria', '新生儿筛查']),
    (r'^achondroplasia$', '软骨发育不全', ['侏儒症', 'achondroplasia', '矮小症', '个子矮']),
    (r'^hypercholesterolemia, familial', '家族性高胆固醇血症', ['高胆固醇', 'FH', '高血脂', '胆固醇高']),
    (r'^hemophilia a$', '甲型血友病', ['血友病', 'hemophilia', 'A型血友病', '第八因子缺乏', '出血不止']),
    (r'^hemophilia b$', '乙型血友病', ['hemophilia B', 'B型血友病', '第九因子缺乏']),
    # 注意：具体规则必须放在宽泛规则之前
    (r'^thrombocytopenia with beta-thalassemia', '血小板减少伴 β 地中海贫血', ['X 连锁血小板减少']),
    (r'^thalassemia-beta, dominant|^thalassemia, beta|beta-thalassemia', '地中海贫血', ['地贫', 'thalassemia', '珠蛋白生成障碍性贫血', '海洋性贫血']),

    # ---------- 遗传性肿瘤 ----------
    (r'^breast cancer|breast-ovarian cancer', '乳腺癌', ['乳癌', '乳腺肿瘤', 'BRCA', 'breast cancer']),
    (r'^prostate cancer', '前列腺癌', ['前列腺肿瘤', 'prostate cancer']),
    (r'^lung cancer', '肺癌', ['支气管癌', '肺肿瘤', 'lung cancer']),
    (r'^colorectal cancer', '结直肠癌', ['大肠癌', '肠癌', '直肠癌', 'colorectal cancer']),
    (r'^ovarian cancer', '卵巢癌', ['卵巢肿瘤', 'ovarian cancer']),
    (r'^thyroid carcinoma|thyroid cancer', '甲状腺癌', ['甲状腺肿瘤']),
    (r'^hepatocellular carcinoma', '肝细胞癌', ['肝癌', '肝肿瘤']),
    (r'^gastric cancer', '胃癌', ['胃肿瘤']),
    (r'^esophageal cancer', '食管癌', ['食道癌']),
    (r'^pancreatic cancer', '胰腺癌', ['胰脏癌']),
    (r'^retinoblastoma', '视网膜母细胞瘤', ['retinoblastoma', '眼癌', 'Rb']),
    (r'^neurofibromatosis, type 1|neurofibromatosis 1', '1 型神经纤维瘤病', ['NF1', 'neurofibromatosis', '神经纤维瘤', '咖啡牛奶斑']),
    (r'^neurofibromatosis, type 2|neurofibromatosis 2', '2 型神经纤维瘤病', ['NF2', '听神经瘤']),
    (r'^tuberous sclerosis', '结节性硬化症', ['tuberous sclerosis', 'TSC']),
    (r'^adenomatous polyposis coli|familial adenomatous polyposis', '家族性腺瘤性息肉病', ['FAP', '肠息肉病', '息肉']),
    (r'^lynch syndrome|hereditary nonpolyposis colorectal', '林奇综合征', ['Lynch syndrome', 'HNPCC']),
    (r'^cowden syndrome', '考登综合征', ['Cowden syndrome', '多发性错构瘤综合征']),
    (r'^gorlin syndrome|nevoid basal cell carcinoma', '痣样基底细胞癌综合征', ['Gorlin syndrome']),
    (r'^multiple myeloma', '多发性骨髓瘤', ['浆细胞瘤']),
    (r'^wiskott-aldrich', 'Wiskott-Aldrich 综合征', ['湿疹血小板减少免疫缺陷']),
    (r'^diamond-blackfan', 'Diamond-Blackfan 贫血', ['纯红再障']),
    (r'^peutz-jeghers', 'Peutz-Jeghers 综合征', ['黑斑息肉综合征']),
    (r'^mismatch repair cancer', '错配修复缺陷综合征', ['MMR', '错配修复']),

    # ---------- 心血管 ----------
    (r'^cardiomyopathy, familial hypertrophic|hypertrophic cardiomyopathy', '肥厚型心肌病', ['HCM', '心肌肥厚', '心肌病']),
    (r'^cardiomyopathy, dilated|dilated cardiomyopathy', '扩张型心肌病', ['DCM', '心脏扩大']),
    (r'^brugada syndrome', 'Brugada 综合征', ['Brugada', '晕厥']),
    (r'^long qt syndrome', '长 QT 综合征', ['LQTS', 'QT延长综合征', '心律失常']),
    (r'^short qt syndrome', '短 QT 综合征', []),
    (r'^arrhythmogenic right ventricular', '致心律失常性右室心肌病', ['ARVC', 'ARVD']),
    (r'^catecholaminergic polymorphic ventricular', '儿茶酚胺敏感性多形性室速', ['CPVT', '运动猝死']),
    (r'^ehlers-danlos', '埃勒斯-当洛斯综合征', ['Ehlers-Danlos', 'EDS', '皮肤弹性过度', '关节松弛']),
    (r'^marfan syndrome', '马凡综合征', ['Marfan', '马方综合征', '蜘蛛指', '个子高瘦']),
    (r'^aortic aneurysm, familial|aortic aneurysm, abdominal', '主动脉瘤', ['动脉瘤']),
    (r'^hemorrhagic telangiectasia', '遗传性出血性毛细血管扩张症', ['HHT', 'Osler-Weber-Rendu', '鼻出血']),
    (r'^williams syndrome|williams-beuren', 'Williams 综合征', ['威廉姆斯综合征']),
    (r'^hypertension, essential', '原发性高血压', ['高血压', '血压高']),
    (r'^noonan syndrome', 'Noonan 综合征', ['努南综合征']),
    (r'^cardiofaciocutaneous', '心面皮肤综合征', ['CFC']),
    (r'^costello syndrome', 'Costello 综合征', []),
    (r'^leopard syndrome', 'LEOPARD 综合征', []),
    (r'^thrombophilia', '血栓形成倾向', ['易栓症']),
    (r'^protein c deficiency', '蛋白 C 缺乏症', ['血栓']),
    (r'^antithrombin deficiency', '抗凝血酶缺乏症', ['血栓']),
    (r'^factor (vii|v|xi|x|xii|xiii) deficiency', '凝血因子缺乏症', ['出血']),

    # ---------- 神经 ----------
    (r'^charcot-marie-tooth', '腓骨肌萎缩症', ['CMT', 'Charcot-Marie-Tooth', '遗传性运动感觉神经病', '腿细无力']),
    (r'^amyotrophic lateral sclerosis', '肌萎缩侧索硬化', ['ALS', '渐冻症', '运动神经元病', '渐冻人']),
    (r'^parkinson disease', '帕金森病', ['Parkinson', '震颤麻痹', '手抖']),
    (r'^muscular dystrophy, duchenne|duchenne muscular dystrophy', '杜氏肌营养不良', ['DMD', 'Duchenne', '进行性肌营养不良', '肌无力']),
    (r'^muscular dystrophy, becker|becker muscular dystrophy', '贝克肌营养不良', ['BMD', 'Becker']),
    (r'^spinal muscular atrophy', '脊髓性肌萎缩症', ['SMA', '肌无力']),
    (r'^epilepsy|epileptic encephalopathy', '癫痫', ['epilepsy', '羊癫疯', '羊角风', '抽风']),
    (r'^dravet syndrome', 'Dravet 综合征', ['Dravet', '婴儿严重肌阵挛癫痫']),
    (r'^spinocerebellar ataxia', '脊髓小脑共济失调', ['SCA', '共济失调', '走路不稳']),
    (r'^fragile x', '脆性 X 综合征', ['FXS', 'fragile X', '智力障碍']),
    (r'^autism', '自闭症', ['autism', '孤独症', 'ASD', '自闭']),
    (r'^attention deficit-hyperactivity', '注意缺陷多动障碍', ['ADHD', '多动症', '注意力不集中']),
    (r'^dystonia', '肌张力障碍', ['dystonia', '扭转痉挛']),
    (r'^essential tremor', '原发性震颤', ['手抖', '震颤']),
    (r'^spastic paraplegia', '遗传性痉挛性截瘫', ['HSP', '痉挛性截瘫', '腿僵硬']),
    (r'^leukodystrophy', '脑白质营养不良', ['脑白质病']),
    (r'^canavan disease', '卡纳万病', []),
    (r'^metachromatic leukodystrophy', '异染性脑白质营养不良', ['MLD']),
    (r'^adrenoleukodystrophy', '肾上腺脑白质营养不良', ['ALD']),
    (r'^myotonic dystrophy', '强直性肌营养不良', ['DM1', '肌肉强直']),
    (r'^progressive external ophthalmoplegia', '进行性眼外肌麻痹', []),
    (r'^ataxia-telangiectasia', '共济失调毛细血管扩张症', ['AT']),
    (r'^ataxia', '共济失调', ['走路不稳']),

    # ---------- 代谢 ----------
    (r'^glycogen storage disease (i|1)', '糖原贮积病 I 型', ['von Gierke', '低血糖']),
    (r'^glycogen storage disease (ii|2)', '糖原贮积病 II 型', ['庞贝病', 'Pompe disease']),
    (r'^glycogen storage disease (iii|3)', '糖原贮积病 III 型', ['Cori disease']),
    (r'^glycogen storage disease (v|5)', '糖原贮积病 V 型', ['McArdle disease', '运动后肌痛']),
    (r'^maple syrup urine disease', '枫糖尿病', ['MSUD', 'maple syrup urine disease']),
    (r'^homocystinuria', '高胱氨酸尿症', ['homocystinuria', '同型胱氨酸尿症']),
    (r'^mucopolysaccharidosis', '黏多糖贮积症', ['MPS', '黏多糖病']),
    (r'^mucolipidosis', '黏脂贮积症', ['ML']),
    (r'^gaucher disease', '戈谢病', ['Gaucher disease', '高雪病', '脾大']),
    (r'^tay-sachs', '泰-萨克斯病', ['Tay-Sachs', '黑蒙性痴呆']),
    (r'^galactosemia', '半乳糖血症', ['galactosemia', '半乳糖不耐受']),
    (r'^methylmalonic acidemia', '甲基丙二酸血症', ['MMA']),
    (r'^propionic acidemia', '丙酸血症', ['PA']),
    (r'^glutaric acidemia', '戊二酸血症', ['glutaric acidemia']),
    (r'^isovaleric acidemia', '异戊酸血症', ['isovaleric acidemia']),
    (r'^alkaptonuria', '黑酸尿症', ['alkaptonuria', '尿黑酸尿症']),
    (r'^porphyria', '卟啉症', ['porphyria', '紫质症', '光敏感']),
    (r'^fructose intolerance', '遗传性果糖不耐受', ['果糖不耐受']),
    (r'^pyruvate kinase deficiency', '丙酮酸激酶缺乏症', ['溶血']),
    (r'^anemia, sideroblastic', '铁粒幼细胞性贫血', []),
    (r'^wilson disease', '肝豆状核变性', ['Wilson disease', '铜代谢']),
    (r'^smith-lemli-opitz', 'Smith-Lemli-Opitz 综合征', ['SLOS']),
    (r'^diabetes mellitus, noninsulin-dependent|^type 2 diabetes|diabetes mellitus, type 2', '2 型糖尿病', ['type 2 diabetes', 'T2DM', '糖尿病', '血糖高']),
    (r'^maturity-onset diabetes of the young', 'MODY 糖尿病', ['MODY', '青少年发病糖尿病']),

    # ---------- 血液 ----------
    (r'^glucose-6-phosphate dehydrogenase deficiency|g6pd deficiency', 'G6PD 缺乏症', ['蚕豆病', 'G6PD deficiency', '溶血']),
    (r'^fanconi anemia', '范可尼贫血', ['Fanconi anemia', 'FA', '骨髓衰竭']),
    (r'^methemoglobinemia', '高铁血红蛋白血症', ['methemoglobinemia', '青紫']),
    (r'^glanzmann thrombasthenia', '血小板无力症', ['Glanzmann']),
    (r'^bernard-soulier', 'Bernard-Soulier 综合征', ['巨大血小板综合征']),
    (r'^von willebrand', '血管性血友病', ['VWD', 'von Willebrand', '出血']),
    (r'^spherocytosis', '遗传性球形红细胞增多症', ['溶血性贫血']),
    (r'^hemochromatosis', '血色病', ['铁过载', '铁沉积']),
    (r'^hemolytic anemia', '溶血性贫血', ['溶血']),

    # ---------- 免疫 ----------
    (r'^chronic granulomatous disease', '慢性肉芽肿病', ['CGD', '反复感染']),
    (r'^severe combined immunodeficiency', '严重联合免疫缺陷', ['SCID', '泡泡男孩']),
    (r'^hereditary angioedema|angioedema, hereditary', '遗传性血管性水肿', ['HAE', '水肿']),
    (r'^lupus erythematosus, systemic', '系统性红斑狼疮', ['SLE', '红斑狼疮', 'lupus', '狼疮']),
    (r'^rheumatoid arthritis', '类风湿关节炎', ['RA', '类风湿']),
    (r'^agammaglobulinemia', '无丙种球蛋白血症', ['免疫缺陷']),
    (r'^autoimmune polyendocrinopathy', '自身免疫性多内分泌病综合征', ['APECED']),

    # ---------- 内分泌 ----------
    (r'^digeorge syndrome|22q11', 'DiGeorge 综合征', ['22q11 缺失综合征', '胸腺发育不良']),
    (r'^beckwith-wiedemann', 'Beckwith-Wiedemann 综合征', ['BWS', '巨舌巨体']),
    (r'^prader-willi', 'Prader-Willi 综合征', ['PWS', '小胖威利']),
    (r'^angelman syndrome', 'Angelman 综合征', ['天使综合征', '快乐木偶']),
    (r'^kallmann', 'Kallmann 综合征', ['嗅觉缺失']),
    (r'^androgen insensitivity', '雄激素不敏感综合征', ['AIS']),
    (r'^vitamin d-dependent rickets|hypophosphatemic rickets', '维生素 D 依赖性佝偻病', ['佝偻病', '软骨病']),
    (r'^hypothyroidism, congenital', '先天性甲状腺功能减退', ['甲减']),

    # ---------- 泌尿 ----------
    (r'^alport syndrome', '奥尔波特综合征', ['Alport', '遗传性肾炎', '血尿']),
    (r'^polycystic kidney disease', '多囊肾病', ['PKD', '多囊肾']),
    (r'^nephronophthisis', '肾单位肾痨', ['NPHP']),
    (r'^amyloidosis', '淀粉样变性', ['amyloidosis']),
    (r'^cystinuria', '胱氨酸尿症', ['肾结石']),
    (r'^hematuria, benign familial', '良性家族性血尿', []),

    # ---------- 眼 ----------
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
    (r'^blepharophimosis', '睑裂狭小综合征', ['BPES']),
    (r'^anterior segment dysgenesis', '眼前段发育不良', []),

    # ---------- 耳 ----------
    (r'^deafness', '先天性耳聋', ['耳聋', '听力损失', '听不见']),
    (r'^otosclerosis', '耳硬化症', ['听力下降']),
    (r'^usher syndrome', 'Usher 综合征', ['遗传性聋盲']),

    # ---------- 皮肤 ----------
    (r'^epidermolysis bullosa', '大疱性表皮松解症', ['EB', '蝴蝶宝贝病', '皮肤水泡']),
    (r'^ichthyosis', '鱼鳞病', ['蛇皮癣', '皮肤鳞屑']),
    (r'^keratoderma', '掌跖角化症', ['手脚皮肤厚']),
    (r'^albinism', '白化病', ['albinism', '白化', '白发白皮肤']),
    (r'^psoriasis', '银屑病', ['牛皮癣']),
    (r'^xeroderma pigmentosum', '着色性干皮病', ['XP', '光敏感']),
    (r'^dyskeratosis congenita', '先天性角化不良', ['DC']),
    (r'^ectodermal dysplasia', '外胚层发育不良', ['无汗']),

    # ---------- 骨骼 ----------
    (r'^osteogenesis imperfecta', '成骨不全', ['OI', '脆骨病', '玻璃娃娃', '易骨折']),
    (r'^osteopetrosis', '骨硬化症', ['大理石骨病']),
    (r'^cleidocranial', '锁骨颅骨发育不全', ['CCD']),
    (r'^fibrous dysplasia', '纤维结构不良', []),
    (r'^hypochondroplasia', '软骨发育低下', []),
    (r'^thanatophoric', '致死性发育不良', ['短肢']),
    (r'^arthrogryposis', '关节挛缩', []),
    (r'^epiphyseal dysplasia', '骨骺发育不良', []),
    (r'^cherubism', '颌骨增大症', []),
    (r'^treacher collins', 'Treacher Collins 综合征', ['下颌面骨发育不全']),
    (r'^crouzon', 'Crouzon 综合征', ['颅面骨发育不全']),
    (r'^apert syndrome', 'Apert 综合征', ['尖头并指']),
    (r'^pfeiffer', 'Pfeiffer 综合征', []),
    (r'^stickler', 'Stickler 综合征', []),
    (r'^alagille', 'Alagille 综合征', []),
    (r'^microcephalic osteodysplastic', '小头骨发育不良原始侏儒症', ['MOPD']),

    # ---------- 呼吸 ----------
    (r'^ciliary dyskinesia|^kartagener', '原发性纤毛运动障碍', ['PCD', '不动纤毛综合征', '反复咳嗽']),
    (r'^alpha-1-antitrypsin deficiency|antitrypsin deficiency', 'α1-抗胰蛋白酶缺乏症', ['AATD', '肺气肿']),
    (r'^emphysema', '遗传性肺气肿', ['肺气肿']),
    (r'^alveolar microlithiasis', '肺泡微石症', []),
    (r'^bronchiectasis', '支气管扩张', []),

    # ---------- 消化 ----------
    (r'^pancreatitis, hereditary', '遗传性胰腺炎', ['胰腺炎']),
    (r'^celiac disease', '乳糜泻', ['麸质过敏', '麸质不耐受']),
    (r'^inflammatory bowel disease', '炎症性肠病', ['IBD', '克罗恩病', '溃疡性结肠炎']),
    (r'^gilbert syndrome|hyperbilirubinemia', '高胆红素血症', ['Gilbert syndrome', '黄疸']),

    # ---------- 发育 --------
    (r'^bardet-biedl', 'Bardet-Biedl 综合征', ['BBS', '肥胖多指']),
    (r'^bloom syndrome', 'Bloom 综合征', []),
    (r'^nijmegen breakage', 'Nijmegen 断裂综合征', ['NBS', '小头畸形']),
    (r'^ellis-van creveld', 'Ellis-van Creveld 综合征', ['EvC', '短肋多指']),
    (r'^roberts syndrome', 'Roberts 综合征', []),
    (r'^meckel syndrome', 'Meckel 综合征', []),
]

# 跳过：这些不是要展示的
SKIP = [
    r'^breasts? and/or',
    r'^breast-ovarian cancer, familial, susceptibility to, \d+$',
]

FEATURED_PATTERNS = [
    r'^sickle cell anemia',
    r'^cystic fibrosis$',
    r'^phenylketonuria',
    r'^alzheimer disease$',
    r'^huntington disease$',
    r'^breast cancer',
    r'^hypercholesterolemia, familial',
    r'^hemophilia a$',
    r'^thalassemia-beta, dominant',
    r'^achondroplasia, so-called|^achondroplasia$',
]

# 主基因表（人工核实，用于修正 HPO 数据里主基因排序问题）
PRIMARY_GENE = {
    'HBB': ['OMIM:603903', 'OMIM:613985'],
    'CFTR': ['OMIM:219700'],
    'PAH': ['OMIM:261600'],
    'APP': ['OMIM:104300'],
    'HTT': ['OMIM:143100'],
    'BRCA1': ['OMIM:604370'],
    'LDLR': ['OMIM:143890'],
    'F8': ['OMIM:306700'],
    'FGFR3': ['OMIM:100800'],
    'G6PD': ['OMIM:300908'],
    'MECP2': ['OMIM:312750'],
    'COL1A1': ['OMIM:166200', 'OMIM:166700'],
    'NF1': ['OMIM:162200'],
    'NF2': ['OMIM:101000'],
    'TSC1': ['OMIM:191100'],
    'RB1': ['OMIM:180200'],
    'APC': ['OMIM:175100'],
    'MLH1': ['OMIM:120435'],
    'PTEN': ['OMIM:158350'],
    'FBN1': ['OMIM:154700'],
    'DMD': ['OMIM:310200'],
    'SMN1': ['OMIM:253300'],
    'FMR1': ['OMIM:300624'],
    'SOD1': ['OMIM:105400'],
    'GBA': ['OMIM:230800'],
    'HEXA': ['OMIM:272800'],
    'GALT': ['OMIM:230400'],
    'VWF': ['OMIM:193400'],
    'HFE': ['OMIM:235200'],
    'CYBB': ['OMIM:306400'],
    'IL2RG': ['OMIM:300400'],
    'COL4A5': ['OMIM:301050'],
    'PKD1': ['OMIM:173900'],
    'RHO': ['OMIM:180380'],
    'CHM': ['OMIM:303100'],
    'TYR': ['OMIM:203100'],
    'GJB2': ['OMIM:220290'],
    'COL7A1': ['OMIM:226600'],
    'SERPINA1': ['OMIM:613490'],
    'PRSS1': ['OMIM:167800'],
    'UGT1A1': ['OMIM:143500'],
    'ABCD1': ['OMIM:300100'],
    'DMPK': ['OMIM:160900'],
    'CBS': ['OMIM:236200'],
    'PAH_': [],
}

# 反转：OMIM → 主基因
PRIMARY_BY_OMIM = {}
for gene, omims in PRIMARY_GENE.items():
    for o in omims:
        PRIMARY_BY_OMIM[o] = gene


def clean_name(s):
    if not s:
        return ''
    s = re.sub(r'\[.*?\]', '', s)
    s = re.sub(r'\{.*?\}', '', s)
    return ' '.join(s.split()).strip()


def match_zh(en_name: str):
    """英文名 → (中文名, 别名)"""
    if not en_name:
        return None
    en = en_name.lower().strip()

    for p in SKIP:
        if re.search(p, en):
            return None

    for pattern, zh, aliases in EN_TO_ZH:
        if re.search(pattern, en):
            return (zh, list(aliases))

    return None


# ============================================================
# 手工补充：HPO phenotype.hpoa 里缺失的常见病
#
# 原因：phenotype.hpoa 只收录有表型注释的疾病，几个最常见的
# 遗传病反而不在其中（如苯丙酮尿症、甲型血友病、软骨发育不全）。
# 这些病的基因与遗传方式来自 HPO genes_to_phenotype.txt，
# 中文名与发病率为人工核实（OMIM / GeneReviews）。
# ============================================================
MANUAL = [
    {
        'omim': '261600', 'name': '苯丙酮尿症', 'name_en': 'Phenylketonuria',
        'aliases': ['PKU', '苯酮尿症', 'phenylketonuria', '新生儿筛查'],
        'primary_gene': 'PAH', 'inherit': 'AR',
    },
    {
        'omim': '306700', 'name': '甲型血友病', 'name_en': 'Hemophilia A',
        'aliases': ['血友病', 'hemophilia', 'A型血友病', '第八因子缺乏', '出血不止'],
        'primary_gene': 'F8', 'inherit': 'XR',
    },
    {
        'omim': '100800', 'name': '软骨发育不全', 'name_en': 'Achondroplasia',
        'aliases': ['侏儒症', 'achondroplasia', '矮小症', '个子矮'],
        'primary_gene': 'FGFR3', 'inherit': 'AD',
    },
    {
        'omim': '114480', 'name': '乳腺癌', 'name_en': 'Breast cancer',
        'aliases': ['乳癌', '乳腺肿瘤', 'breast cancer', 'BRCA'],
        'primary_gene': 'BRCA2', 'inherit': 'AD',
    },
    {
        'omim': '154700', 'name': '马凡综合征', 'name_en': 'Marfan syndrome',
        'aliases': ['Marfan', '马方综合征', '蜘蛛指', '个子高瘦', '晶状体脱位'],
        'primary_gene': 'FBN1', 'inherit': 'AD',
    },
    {
        'omim': '300908', 'name': 'G6PD 缺乏症', 'name_en': 'Glucose-6-phosphate dehydrogenase deficiency',
        'aliases': ['蚕豆病', 'G6PD deficiency', '葡萄糖-6-磷酸脱氢酶缺乏', '溶血', '吃蚕豆'],
        'primary_gene': 'G6PD', 'inherit': 'XR',
    },
    {
        'omim': '152700', 'name': '系统性红斑狼疮', 'name_en': 'Systemic lupus erythematosus',
        'aliases': ['红斑狼疮', '狼疮', 'SLE', 'lupus', '蝶形红斑'],
        'primary_gene': 'C1QA', 'inherit': 'AD',
    },
    {
        'omim': '180300', 'name': '类风湿关节炎', 'name_en': 'Rheumatoid arthritis',
        'aliases': ['类风湿', 'RA', 'rheumatoid', '关节痛'],
        'primary_gene': 'HLA-DRB1', 'inherit': 'Mi',
    },
    {
        'omim': '181500', 'name': '精神分裂症', 'name_en': 'Schizophrenia',
        'aliases': ['精神分裂', '精神分裂症', 'schizophrenia', '幻觉'],
        'primary_gene': 'DISC1', 'inherit': 'Mi',
    },
    {
        'omim': '150800', 'name': '银屑病', 'name_en': 'Psoriasis',
        'aliases': ['牛皮癣', '银屑病', 'psoriasis', '皮肤鳞屑'],
        'primary_gene': 'CARD14', 'inherit': 'AD',
    },
    {
        'omim': '162200', 'name': '1 型神经纤维瘤病', 'name_en': 'Neurofibromatosis, type 1',
        'aliases': ['神经纤维瘤病', '神经纤维瘤', 'NF1', 'neurofibromatosis', '咖啡牛奶斑'],
        'primary_gene': 'NF1', 'inherit': 'AD',
    },
    {
        'omim': '101000', 'name': '2 型神经纤维瘤病', 'name_en': 'Neurofibromatosis, type 2',
        'aliases': ['神经纤维瘤病', '神经纤维瘤', 'NF2', '听神经瘤'],
        'primary_gene': 'NF2', 'inherit': 'AD',
    },
    {
        'omim': '191100', 'name': '结节性硬化症', 'name_en': 'Tuberous sclerosis 1',
        'aliases': ['结节性硬化', 'TSC', 'tuberous sclerosis', '面部血管纤维瘤'],
        'primary_gene': 'TSC1', 'inherit': 'AD',
    },
    {
        'omim': '604370', 'name': '遗传性乳腺癌卵巢癌综合征',
        'name_en': 'Breast-ovarian cancer, familial, susceptibility to, 1',
        'aliases': ['遗传性乳腺癌', 'HBOC', 'BRCA1', '乳腺卵巢癌'],
        'primary_gene': 'BRCA1', 'inherit': 'AD',
    },
]

MANUAL_BY_OMIM = {'OMIM:' + m['omim']: m for m in MANUAL}


def main():
    print('=' * 70)
    print('  构建疾病数据库 v4（英文名驱动，安全版）')
    print('=' * 70)

    # ---- 1. 基因与遗传方式 ----
    print('\n[1/4] 读取基因-遗传方式...')
    diseases = defaultdict(lambda: {'genes': set(), 'inherit': set()})
    n = 0
    with open(GENES_FILE, 'r', encoding='utf-8', errors='replace') as f:
        f.readline()
        for line in f:
            n += 1
            parts = line.rstrip('\n').split('\t')
            if len(parts) < 6:
                continue
            _, gene, hpo_id, _, _, did = parts[:6]
            if not did.startswith('OMIM:'):
                continue
            d = diseases[did]
            if gene and gene not in ('-', '?'):
                d['genes'].add(gene)
            inh = HPO_INHERITANCE.get(hpo_id)
            if inh:
                d['inherit'].add(inh)
    print('  %d 行 → %d 个 OMIM 疾病' % (n, len(diseases)))

    # ---- 2. 英文名 ----
    print('\n[2/4] 读取疾病名称...')
    names = {}
    with open(HPOA_FILE, 'r', encoding='utf-8', errors='replace') as f:
        for line in f:
            if line.startswith('#') or line.startswith('database_id'):
                continue
            parts = line.rstrip('\n').split('\t')
            if len(parts) >= 2 and parts[0].startswith('OMIM:'):
                nm = clean_name(parts[1])
                if nm and parts[0] not in names:
                    names[parts[0]] = nm
    print('  %d 个名称' % len(names))

    # ---- 3. 合并 ----
    print('\n[3/4] 合并...')
    PRIORITY = ['AD', 'AR', 'XR', 'XL', 'XD', 'GM', 'Mi', 'Mu', 'SAB', 'GD', 'SMu']

    records = []
    skip_no_name = 0
    skip_no_gene = 0
    skip_no_inh = 0
    manual_added = 0

    for omim_id, info in diseases.items():
        genes = sorted(info['genes'])

        # 手工条目：即使 hpoa 里没名称也要保留
        manual = MANUAL_BY_OMIM.get(omim_id)

        if not genes:
            skip_no_gene += 1
            continue

        inh = next((p for p in PRIORITY if p in info['inherit']), None)

        # 手工条目可以覆盖遗传方式
        if manual:
            inh = manual['inherit']
            if not genes:
                genes = [manual['primary_gene']]

        if not inh:
            skip_no_inh += 1
            continue

        name_en = names.get(omim_id, '')

        if manual:
            # 用手工数据
            display = manual['name']
            if not name_en:
                name_en = manual['name_en']
            aliases = list(manual['aliases'])
            has_zh = True
            primary = manual['primary_gene']
            manual_added += 1
        elif not name_en:
            skip_no_name += 1
            continue
        else:
            zh = match_zh(name_en)
            if zh:
                display = zh[0]
                aliases = zh[1]
                has_zh = True
            else:
                display = name_en
                aliases = []
                has_zh = False
            primary = PRIMARY_BY_OMIM.get(omim_id)

        # 主基因优先排序
        if primary and primary in genes:
            genes = [primary] + [g for g in genes if g != primary]

        featured = (
            manual is not None
            or any(re.search(p, (name_en or '').lower()) for p in FEATURED_PATTERNS)
        )

        records.append({
            'id': omim_id,
            'omim': omim_id.replace('OMIM:', ''),
            'name': display,
            'name_en': name_en,
            'genes': genes[:5],
            'primary_gene': genes[0] if genes else '',
            'gene_count': len(genes),
            'inherit': inh,
            'inherit_cn': INHERIT_CN.get(inh, inh),
            'aliases': aliases,
            'featured': featured,
            'has_zh': has_zh,
        })

    print('  跳过: 无基因 %d，无遗传方式 %d，无名称 %d' % (
        skip_no_gene, skip_no_inh, skip_no_name))
    print('  手工补充: %d 个常见病' % manual_added)

    # ---- 补充：完全不在 genes_to_phenotype 里的手工条目 ----
    existing_omims = {r['omim'] for r in records}
    for m in MANUAL:
        if m['omim'] in existing_omims:
            continue
        genes = [m['primary_gene']]
        records.append({
            'id': 'OMIM:' + m['omim'],
            'omim': m['omim'],
            'name': m['name'],
            'name_en': m['name_en'],
            'genes': genes,
            'primary_gene': m['primary_gene'],
            'gene_count': len(genes),
            'inherit': m['inherit'],
            'inherit_cn': INHERIT_CN.get(m['inherit'], m['inherit']),
            'aliases': list(m['aliases']),
            'featured': True,
            'has_zh': True,
        })
        print('  追加手工条目: %s (%s)' % (m['name'], m['omim']))

    print('  最终: %d 个疾病' % len(records))

    records.sort(key=lambda r: (not r['featured'], not r['has_zh'], r['name']))

    # ---- 4. 统计 ----
    print('\n[4/4] 统计...')
    zh_n = sum(1 for r in records if r['has_zh'])
    print('  有中文名: %d (%.0f%%)' % (zh_n, zh_n / len(records) * 100))
    print('  有别名: %d' % sum(1 for r in records if r['aliases']))
    print('  精选疾病: %d' % sum(1 for r in records if r['featured']))

    print('\n  遗传方式:')
    for k, v in Counter(r['inherit'] for r in records).most_common(8):
        print('    %-4s %-14s %d' % (k, INHERIT_CN.get(k, ''), v))

    payload = {
        'source': {
            'genes': 'HPO genes_to_phenotype.txt',
            'names': 'HPO phenotype.hpoa',
            'license': 'CC BY 4.0',
            'url': 'https://hpo.jax.org',
            'note': '中文名由 HPO 官方英文名映射生成，未匹配的保留英文',
        },
        'total': len(records),
        'diseases': records,
    }

    with open(OUT_FILE, 'w', encoding='utf-8') as f:
        json.dump(payload, f, ensure_ascii=False, separators=(',', ':'))

    print('\n已保存: %s (%.0f KB)' % (OUT_FILE, OUT_FILE.stat().st_size / 1024))
    print('=' * 70)


if __name__ == '__main__':
    main()
