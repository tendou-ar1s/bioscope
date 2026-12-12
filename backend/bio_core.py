"""
BioScope 核心算法模块
纯 Python 实现，不依赖 numpy/scipy

包含：
1. 序列基础分析（GC 含量、分子量、碱基组成）
2. ORF 预测（6 框扫描）
3. 密码子使用偏好（RSCU）
4. 限制性酶切位点扫描
5. Needleman-Wunsch 全局比对
6. Smith-Waterman 局部比对
7. Hirschberg 线性空间比对（优化版）
8. k-mer 快速预筛
"""

from typing import List, Dict, Tuple, Optional

# ============================================================
# 常量表
# ============================================================

# 标准遗传密码表（DNA 密码子 -> 氨基酸单字母）
CODON_TABLE = {
    'TTT': 'F', 'TTC': 'F', 'TTA': 'L', 'TTG': 'L',
    'CTT': 'L', 'CTC': 'L', 'CTA': 'L', 'CTG': 'L',
    'ATT': 'I', 'ATC': 'I', 'ATA': 'I', 'ATG': 'M',
    'GTT': 'V', 'GTC': 'V', 'GTA': 'V', 'GTG': 'V',
    'TCT': 'S', 'TCC': 'S', 'TCA': 'S', 'TCG': 'S',
    'CCT': 'P', 'CCC': 'P', 'CCA': 'P', 'CCG': 'P',
    'ACT': 'T', 'ACC': 'T', 'ACA': 'T', 'ACG': 'T',
    'GCT': 'A', 'GCC': 'A', 'GCA': 'A', 'GCG': 'A',
    'TAT': 'Y', 'TAC': 'Y', 'TAA': '*', 'TAG': '*',
    'CAT': 'H', 'CAC': 'H', 'CAA': 'Q', 'CAG': 'Q',
    'AAT': 'N', 'AAC': 'N', 'AAA': 'K', 'AAG': 'K',
    'GAT': 'D', 'GAC': 'D', 'GAA': 'E', 'GAG': 'E',
    'TGT': 'C', 'TGC': 'C', 'TGA': '*', 'TGG': 'W',
    'CGT': 'R', 'CGC': 'R', 'CGA': 'R', 'CGG': 'R',
    'AGT': 'S', 'AGC': 'S', 'AGA': 'R', 'AGG': 'R',
    'GGT': 'G', 'GGC': 'G', 'GGA': 'G', 'GGG': 'G',
}

# 氨基酸分子量（Da）
AA_MASS = {
    'A': 89.09, 'R': 174.20, 'N': 132.12, 'D': 133.10, 'C': 121.15,
    'E': 147.13, 'Q': 146.15, 'G': 75.07, 'H': 155.16, 'I': 131.17,
    'L': 131.17, 'K': 146.19, 'M': 149.21, 'F': 165.19, 'P': 115.13,
    'S': 105.09, 'T': 119.12, 'W': 204.23, 'Y': 181.19, 'V': 117.15,
}

# 核苷酸分子量（Da，单磷酸形式）
NT_MASS = {'A': 331.2, 'T': 322.2, 'G': 347.2, 'C': 307.2}

# 氨基酸中文名
AA_NAME_CN = {
    'A': '丙氨酸', 'R': '精氨酸', 'N': '天冬酰胺', 'D': '天冬氨酸',
    'C': '半胱氨酸', 'E': '谷氨酸', 'Q': '谷氨酰胺', 'G': '甘氨酸',
    'H': '组氨酸', 'I': '异亮氨酸', 'L': '亮氨酸', 'K': '赖氨酸',
    'M': '甲硫氨酸', 'F': '苯丙氨酸', 'P': '脯氨酸', 'S': '丝氨酸',
    'T': '苏氨酸', 'W': '色氨酸', 'Y': '酪氨酸', 'V': '缬氨酸',
    '*': '终止',
}

# 常用限制性内切酶（识别位点）
RESTRICTION_ENZYMES = {
    'EcoRI': 'GAATTC',
    'BamHI': 'GGATCC',
    'HindIII': 'AAGCTT',
    'XhoI': 'CTCGAG',
    'SalI': 'GTCGAC',
    'PstI': 'CTGCAG',
    'NotI': 'GCGGCCGC',
    'XbaI': 'TCTAGA',
    'SmaI': 'CCCGGG',
    'KpnI': 'GGTACC',
    'SacI': 'GAGCTC',
    'NcoI': 'CCATGG',
    'NdeI': 'CATATG',
    'BglII': 'AGATCT',
    'SpeI': 'ACTAGT',
    'TaqI': 'TCGA',
    'AluI': 'AGCT',
    'HaeIII': 'GGCC',
}

COMPLEMENT = {'A': 'T', 'T': 'A', 'G': 'C', 'C': 'G', 'N': 'N'}


# ============================================================
# 1. 序列清洗与基础分析
# ============================================================

def clean_sequence(seq: str, seq_type: str = 'dna') -> str:
    """
    清洗序列：去掉空白、数字、FASTA 头，统一大写

    seq_type: 'dna' | 'rna' | 'protein'
    """
    if not seq:
        return ''

    # 去掉 FASTA 头行
    lines = []
    for line in seq.split('\n'):
        if line.startswith('>'):
            continue
        lines.append(line)
    seq = ''.join(lines)

    # 去掉空白、数字、连字符等
    seq = ''.join(c for c in seq if c.isalpha())
    seq = seq.upper()

    if seq_type == 'dna':
        # U 转 T（兼容 RNA）
        seq = seq.replace('U', 'T')
        # 只保留 ACGTN
        seq = ''.join(c for c in seq if c in 'ACGTN')
    elif seq_type == 'rna':
        seq = seq.replace('T', 'U')
        seq = ''.join(c for c in seq if c in 'ACGUN')
    elif seq_type == 'protein':
        valid = set('ACDEFGHIKLMNPQRSTVWY*')
        seq = ''.join(c for c in seq if c in valid)

    return seq


def reverse_complement(seq: str) -> str:
    """反向互补链"""
    return ''.join(COMPLEMENT.get(c, 'N') for c in reversed(seq))


def basic_stats(seq: str) -> Dict:
    """基础统计：长度、GC 含量、碱基组成、分子量"""
    n = len(seq)
    if n == 0:
        return {'length': 0}

    counts = {b: seq.count(b) for b in 'ACGTN'}
    gc = counts['G'] + counts['C']
    at = counts['A'] + counts['T']

    # 分子量（单链近似：各核苷酸单磷酸质量之和 - 水解水）
    mass = sum(NT_MASS.get(b, 0) * counts[b] for b in 'ACGT')
    mass = mass - (n - 1) * 18.02 if n > 0 else 0

    # 熔解温度（Wallace 规则，适用于 <= 14bp 短序列）
    tm_wallace = 2 * at + 4 * gc

    # GC-skew：(G-C)/(G+C)
    gc_skew = (counts['G'] - counts['C']) / gc if gc > 0 else 0

    return {
        'length': n,
        'gc_content': round(gc / n * 100, 2) if n else 0,
        'at_content': round(at / n * 100, 2) if n else 0,
        'base_counts': counts,
        'molecular_weight': round(mass, 1),
        'tm_wallace': round(tm_wallace, 1),
        'gc_skew': round(gc_skew, 3),
    }


def gc_profile(seq: str, window: int = 50) -> List[Dict]:
    """
    滑窗 GC 含量曲线
    返回每个窗口的起始位置和 GC 百分比
    """
    n = len(seq)
    if n < window:
        return []

    # 自适应窗口：序列太短就缩小窗口
    while window > 10 and n < window * 2:
        window //= 2
    if n < window:
        return []

    step = max(1, window // 5)
    out = []
    for i in range(0, n - window + 1, step):
        w = seq[i:i + window]
        gc = (w.count('G') + w.count('C')) / len(w) * 100
        out.append({
            'pos': i,
            'gc': round(gc, 2),
        })
    return out


# ============================================================
# 2. ORF 预测（6 框扫描）
# ============================================================

def translate(seq: str) -> str:
    """按标准密码表翻译（忽略不完整的末尾）"""
    prot = []
    for i in range(0, len(seq) - 2, 3):
        codon = seq[i:i + 3]
        prot.append(CODON_TABLE.get(codon, 'X'))
    return ''.join(prot)


def find_orfs(seq: str, min_length: int = 30, both_strands: bool = True) -> List[Dict]:
    """
    预测开放阅读框（ORF）

    min_length: 最短 ORF 核苷酸长度
    both_strands: 是否扫描反向互补链

    算法：对 6 个阅读框（3 forward + 3 reverse）分别扫描，
    从起始密码子 ATG 开始，到最近的终止密码子结束。
    """
    results = []

    strands = [(seq, '+')]
    if both_strands:
        strands.append((reverse_complement(seq), '-'))

    for s, strand in strands:
        for frame in range(3):
            i = frame
            while i + 3 <= len(s):
                codon = s[i:i + 3]
                if codon == 'ATG':
                    # 找到起始密码子，向后找终止密码子
                    j = i + 3
                    while j + 3 <= len(s):
                        stop = s[j:j + 3]
                        if stop in ('TAA', 'TAG', 'TGA'):
                            orf_len = j + 3 - i
                            if orf_len >= min_length:
                                orf_seq = s[i:j + 3]
                                prot = translate(orf_seq[:-3])  # 不含终止密码子
                                results.append({
                                    'start': i if strand == '+' else len(seq) - (j + 3),
                                    'end': j + 3 if strand == '+' else len(seq) - i,
                                    'length_nt': orf_len,
                                    'length_aa': len(prot),
                                    'frame': (frame + 1) * (1 if strand == '+' else -1),
                                    'strand': strand,
                                    'sequence': orf_seq[:60] + ('...' if orf_len > 60 else ''),
                                    'protein': prot[:40] + ('...' if len(prot) > 40 else ''),
                                })
                            break
                        j += 3
                i += 3

    # 按长度排序，取前若干个
    results.sort(key=lambda x: -x['length_nt'])
    return results[:20]


def find_all_orfs_linear(seq: str, min_length: int = 30) -> List[Dict]:
    """
    线性扫描所有 ORF（不做嵌套，性能更好）
    用于长序列（>10kb）
    """
    results = []
    for s, strand in [(seq, '+'), (reverse_complement(seq), '-')]:
        for frame in range(3):
            pos = frame
            orf_start = None
            while pos + 3 <= len(s):
                codon = s[pos:pos + 3]
                if orf_start is None:
                    if codon == 'ATG':
                        orf_start = pos
                else:
                    if codon in ('TAA', 'TAG', 'TGA'):
                        length = pos + 3 - orf_start
                        if length >= min_length:
                            results.append({
                                'start': orf_start if strand == '+' else len(seq) - (pos + 3),
                                'end': pos + 3 if strand == '+' else len(seq) - orf_start,
                                'length_nt': length,
                                'frame': (frame + 1) * (1 if strand == '+' else -1),
                                'strand': strand,
                            })
                        orf_start = None
                pos += 3

    results.sort(key=lambda x: -x['length_nt'])
    return results[:30]


# ============================================================
# 3. 密码子使用偏好（RSCU）
# ============================================================

# 同义密码子分组
SYNONYMOUS_GROUPS = {}
for codon, aa in CODON_TABLE.items():
    SYNONYMOUS_GROUPS.setdefault(aa, []).append(codon)


def codon_usage(seq: str) -> Dict:
    """
    计算密码子使用频率与 RSCU

    RSCU = 该密码子实际次数 / 该氨基酸所有同义密码子平均期望次数
    RSCU = 1 表示无偏好，>1 表示偏好，<1 表示避免
    """
    # 统计所有完整密码子
    codons = []
    for i in range(0, len(seq) - 2, 3):
        c = seq[i:i + 3]
        if c in CODON_TABLE:
            codons.append(c)

    total = len(codons)
    if total == 0:
        return {'total_codons': 0, 'usage': []}

    counts = {}
    for c in codons:
        counts[c] = counts.get(c, 0) + 1

    # 按氨基酸分组计算 RSCU
    usage = []
    for aa, group in SYNONYMOUS_GROUPS.items():
        if aa == '*':
            continue
        total_aa = sum(counts.get(c, 0) for c in group)
        if total_aa == 0:
            continue
        n_syn = len(group)
        for c in group:
            cnt = counts.get(c, 0)
            rscu = (cnt * n_syn / total_aa) if total_aa > 0 else 0
            usage.append({
                'codon': c,
                'aa': aa,
                'aa_cn': AA_NAME_CN.get(aa, aa),
                'count': cnt,
                'freq': round(cnt / total * 100, 2) if total else 0,
                'rscu': round(rscu, 3),
            })

    usage.sort(key=lambda x: (-x['count'], x['codon']))

    # GC3s：第三位是 G 或 C 的密码子比例（基因表达水平的代理指标）
    gc3 = sum(1 for c in codons if c[2] in 'GC') / total

    return {
        'total_codons': total,
        'gc3s': round(gc3 * 100, 2),
        'usage': usage[:40],  # 返回前 40 个
    }


# ============================================================
# 4. 限制性酶切位点扫描
# ============================================================

def find_restriction_sites(seq: str, enzymes: Optional[List[str]] = None) -> List[Dict]:
    """
    扫描限制性内切酶识别位点

    同时扫描正链和反链（回文位点两条链相同，非回文位点需正反都查）
    """
    if enzymes is None:
        enzymes = list(RESTRICTION_ENZYMES.keys())

    rc = reverse_complement(seq)
    out = []

    for enz in enzymes:
        site = RESTRICTION_ENZYMES.get(enz)
        if not site:
            continue

        positions = []
        # 正链扫描
        start = 0
        while True:
            idx = seq.find(site, start)
            if idx == -1:
                break
            positions.append({
                'pos': idx + 1,  # 1-based
                'strand': '+',
            })
            start = idx + 1

        # 反链扫描（只对非回文位点）
        if site != reverse_complement(site):
            start = 0
            while True:
                idx = rc.find(site, start)
                if idx == -1:
                    break
                positions.append({
                    'pos': len(seq) - idx - len(site) + 1,
                    'strand': '-',
                })
                start = idx + 1

        if positions:
            positions.sort(key=lambda x: x['pos'])
            out.append({
                'enzyme': enz,
                'site': site,
                'count': len(positions),
                'positions': positions[:50],  # 最多返回 50 个位置
            })

    out.sort(key=lambda x: -x['count'])
    return out
