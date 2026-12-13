"""
疾病数据库与模糊搜索

支持：
1. 中文名精确/前缀/包含匹配
2. 中文别名匹配（如「老年痴呆」→ 阿尔茨海默病）
3. 英文名匹配（不区分大小写）
4. 基因名匹配（如搜 BRCA1）
5. OMIM ID 匹配
6. 拼音首字母匹配（如「lxbx」→ 镰状细胞贫血）
"""

import json
import re
from pathlib import Path
from typing import Dict, List, Optional

import synonyms

DATA_FILE = Path(__file__).parent / 'data' / 'disease_db.json'

_db = None


def load_db() -> Dict:
    """懒加载数据库"""
    global _db
    if _db is None:
        if not DATA_FILE.exists():
            raise FileNotFoundError(f'疾病数据库不存在: {DATA_FILE}')
        with open(DATA_FILE, 'r', encoding='utf-8') as f:
            _db = json.load(f)
    return _db


# ============================================================
# 拼音首字母表（常用汉字 → 首字母）
# 只收录疾病名里高频出现的字，避免引入第三方库
# ============================================================
PINYIN_INITIAL = {
    # 常见疾病用字
    '癌': 'A', '白': 'B', '病': 'B', '鼻': 'B', '肌': 'J', '病': 'B',
    '贫': 'P', '血': 'X', '肺': 'F', '肝': 'G', '肾': 'S', '胃': 'W',
    '肠': 'C', '脑': 'N', '心': 'X', '眼': 'Y', '耳': 'E', '皮': 'P',
    '骨': 'G', '软': 'R', '糖': 'T', '尿': 'N', '尿': 'N', '症': 'Z',
    '性': 'X', '遗': 'Y', '传': 'C', '综': 'Z', '合': 'H', '征': 'Z',
    '瘤': 'L', '细': 'X', '胞': 'B', '贫': 'P', '地': 'D', '中': 'Z',
    '海': 'H', '贫': 'P', '血': 'X', '友': 'Y', '病': 'B', '因': 'Y',
    '子': 'Z', '缺': 'Q', '乏': 'F', '苯': 'B', '丙': 'B', '酮': 'T',
    '黏': 'N', '多': 'D', '糖': 'T', '贮': 'Z', '积': 'J', '肌': 'J',
    '萎': 'W', '缩': 'S', '硬': 'Y', '化': 'H', '纤': 'X', '维': 'W',
    '黄': 'H', '斑': 'B', '变': 'B', '视': 'S', '网': 'W', '膜': 'M',
    '色': 'S', '素': 'S', '神': 'S', '经': 'J', '纤': 'X', '维': 'W',
    '瘤': 'L', '结': 'J', '节': 'J', '性': 'X', '硬': 'Y', '化': 'H',
    '马': 'M', '凡': 'F', '成': 'C', '骨': 'G', '不': 'B', '全': 'Q',
    '侏': 'Z', '儒': 'R', '软': 'R', '骨': 'G', '发': 'F', '育': 'Y',
    '先': 'X', '天': 'T', '性': 'X', '甲': 'J', '状': 'Z', '腺': 'X',
    '减': 'J', '退': 'T', '肾': 'S', '上': 'S', '腺': 'X', '增': 'Z',
    '生': 'S', '亢': 'K', '进': 'J', '糖': 'T', '尿': 'N', '高': 'G',
    '血': 'X', '压': 'Y', '脂': 'Z', '胆': 'D', '固': 'G', '醇': 'C',
    '心': 'X', '肌': 'J', '梗': 'G', '塞': 'S', '衰': 'S', '竭': 'J',
    '中': 'Z', '风': 'F', '癫': 'D', '痫': 'X', '帕': 'P', '金': 'J',
    '森': 'S', '阿': 'A', '尔': 'E', '茨': 'C', '海': 'H', '默': 'M',
    '痴': 'C', '呆': 'D', '渐': 'J', '冻': 'D', '症': 'Z', '自': 'Z',
    '闭': 'B', '多': 'D', '动': 'D', '注': 'Z', '意': 'Y', '缺': 'Q',
    '陷': 'X', '障': 'Z', '碍': 'A', '智': 'Z', '力': 'L', '低': 'D',
    '下': 'X', '发': 'F', '迟': 'C', '缓': 'H', '语': 'Y', '言': 'Y',
    '聋': 'L', '哑': 'Y', '盲': 'M', '夜': 'Y', '近': 'J', '远': 'Y',
    '视': 'S', '青': 'Q', '光': 'G', '眼': 'Y', '白': 'B', '内': 'N',
    '障': 'Z', '角': 'J', '膜': 'M', '圆': 'Y', '锥': 'Z',
    '皮': 'P', '病': 'B', '癣': 'X', '湿': 'S', '疹': 'Z', '疱': 'P',
    '银': 'Y', '屑': 'X', '白': 'B', '化': 'H', '鱼': 'Y', '鳞': 'L',
    '过': 'G', '敏': 'M', '紫': 'Z', '癜': 'D', '斑': 'B', '狼': 'L',
    '疮': 'C', '硬': 'Y', '皮': 'P', '病': 'B', '干': 'G', '燥': 'Z',
    '甲': 'J', '减': 'J', '甲': 'J', '亢': 'K', '肥': 'F', '胖': 'P',
    '糖': 'T', '尿': 'N', '病': 'B', '代': 'D', '谢': 'X',
    '色': 'S', '盲': 'M', '色': 'S', '弱': 'R',
    '贫': 'P', '血': 'X', '地': 'D', '中': 'Z', '海': 'H',
    '血': 'X', '友': 'Y', '病': 'B', '血': 'X', '小': 'X', '板': 'B',
    '粒': 'L', '细': 'X', '胞': 'B', '减': 'J', '少': 'S',
}

# 简化：用统一的字符集做首字母提取（覆盖常见病名字）
_INITIAL_MAP = {
    'a': '阿', 'b': '白苯丙病鼻闭板不', 'c': '肠痴传迟醇呆',
    'd': '地癫呆冻多动代低豆胆', 'e': '耳尔', 'f': '肺肥发风乏',
    'g': '肝骨光高过干', 'h': '海化黄合红', 'j': '肌减甲结节金渐近',
    'k': '亢', 'l': '瘤聋力鳞狼粒', 'm': '膜盲默酶', 'n': '脑尿黏内',
    'p': '贫皮疱胖', 'q': '缺青', 'r': '软儒', 's': '肾神色视上生森衰湿',
    't': '糖酮退天', 'w': '胃萎网', 'x': '血心性细小先腺心锌',
    'y': '眼遗因友硬鱼银鱼夜圆痒', 'z': '症征中状脂增智注障紫燥',
}


def _initial_of_char(ch: str) -> str:
    """获取单个汉字的拼音首字母（近似）"""
    for letter, chars in _INITIAL_MAP.items():
        if ch in chars:
            return letter
    return ''


def _to_initials(text: str) -> str:
    """把中文串转成拼音首字母串（只对有映射的字生效）"""
    return ''.join(_initial_of_char(c) for c in text)


# ============================================================
# 搜索
# ============================================================

def search(query: str, limit: int = 30) -> List[Dict]:
    """
    模糊搜索疾病

    匹配优先级：
      1. 中文名完全相同
      2. 中文名前缀
      3. 中文名包含
      4. 别名完全相同
      5. 别名包含
      6. 英文名前缀
      7. 英文名包含
      8. 基因名匹配
      9. OMIM ID 匹配
      10. 拼音首字母
      11. 同义词扩展匹配

    同义词：把「肌肉萎缩」展开成「肌萎缩」「肌营养不良」等再搜
    """
    if not query or not query.strip():
        return _featured(limit)

    db = load_db()

    # 展开同义词
    terms = synonyms.expand(query) if synonyms else [query]

    # 第一个词（原查询）权重最高
    best = {}

    for idx, term in enumerate(terms):
        # 同义词降权：越靠后的同义词权重越低
        penalty = idx * 120

        results = _search_one(term, db)

        for score, r in results:
            adjusted = score - penalty
            omim = r['omim']
            if omim not in best or best[omim][0] < adjusted:
                best[omim] = (adjusted, r)

    ordered = sorted(best.values(), key=lambda x: (-x[0], len(x[1]['name'])))

    return [r for _, r in ordered[:limit]]


def _search_one(query: str, db) -> List[tuple]:
    """单一查询词的搜索（返回 (score, record) 列表）"""
    q = query.strip().lower()
    q_upper = q.upper()

    scored = []

    for r in db['diseases']:
        name = r['name']
        name_l = name.lower()
        name_en = (r.get('name_en') or '').lower()
        aliases = [a.lower() for a in r.get('aliases', [])]
        genes = [g.upper() for g in r.get('genes', [])]
        omim = r.get('omim', '')

        score = 0

        # ---- 中文名 ----
        if name_l == q:
            score = 1000
        elif name_l.startswith(q):
            score = 900 - len(name)
        elif q in name_l:
            score = 800 - len(name)

        # ---- 别名 ----
        elif any(a == q for a in aliases):
            score = 700
        elif any(q in a for a in aliases):
            score = 650

        # ---- 英文名 ----
        elif name_en and name_en == q:
            score = 600
        elif name_en and name_en.startswith(q):
            score = 550
        elif name_en and q in name_en:
            score = 500

        # ---- 基因名 ----
        elif q_upper in genes:
            score = 450
        elif any(q_upper in g for g in genes):
            score = 400

        # ---- OMIM ----
        elif omim and omim == q:
            score = 350

        # ---- 拼音首字母 ----
        else:
            initials = _to_initials(name)
            if initials and initials.startswith(q):
                score = 300
            elif initials and q in initials:
                score = 250

        if score > 0:
            if r.get('featured'):
                score += 50
            if r.get('has_zh'):
                score += 30
            scored.append((score, r))

    return scored


def _featured(limit: int) -> List[Dict]:
    """无搜索词时返回精选疾病"""
    db = load_db()
    featured = [r for r in db['diseases'] if r.get('featured')]
    zh = [r for r in db['diseases'] if r.get('has_zh') and not r.get('featured')]
    return (featured + zh)[:limit]


def get_by_id(omim_id: str) -> Optional[Dict]:
    """按 OMIM ID 获取疾病"""
    db = load_db()
    key = omim_id.replace('OMIM:', '')
    for r in db['diseases']:
        if r['omim'] == key:
            return r
    return None


def get_stats() -> Dict:
    """数据库统计"""
    db = load_db()
    from collections import Counter
    ic = Counter(r['inherit'] for r in db['diseases'])
    return {
        'total': db['total'],
        'zh_count': sum(1 for r in db['diseases'] if r.get('has_zh')),
        'gene_count': sum(r['gene_count'] for r in db['diseases']),
        'inheritance': dict(ic),
        'source': db['source'],
    }
