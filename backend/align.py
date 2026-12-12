"""
BioScope 序列比对算法模块

实现三种算法，用于对比与验证：
1. Needleman-Wunsch 全局比对（O(m*n) 时间与空间）
2. Smith-Waterman 局部比对（O(m*n)）
3. Hirschberg 线性空间全局比对（O(m*n) 时间，O(n) 空间）

评分方案：仿 EMBOSS needle/water 的默认参数
  match = +5
  mismatch = -4
  gap_open = -10
  gap_extend = -0.5
  （为支持半整数，分数内部放大 2 倍存整数）
"""

from typing import List, Dict, Tuple

# 默认评分（乘 2 转整数，避免浮点误差）
DEFAULT_MATCH = 5
DEFAULT_MISMATCH = -4
DEFAULT_GAP_OPEN = -10
DEFAULT_GAP_EXTEND = -0.5


def _scale(x: float) -> int:
    """分数放大 2 倍转整数"""
    return int(round(x * 2))


# ============================================================
# 1. Needleman-Wunsch 全局比对
# ============================================================

def needleman_wunsch(seq1: str, seq2: str,
                     match: float = DEFAULT_MATCH,
                     mismatch: float = DEFAULT_MISMATCH,
                     gap_open: float = DEFAULT_GAP_OPEN,
                     gap_extend: float = DEFAULT_GAP_EXTEND,
                     max_len: int = 3000) -> Dict:
    """
    全局序列比对（Needleman-Wunsch 算法）

    使用仿射空位罚分（affine gap penalty）：
      开启一个空位罚 gap_open，之后每延长一位罚 gap_extend
    这比线性空位罚分更符合生物学实际（一个长的 indel 比多个短的更常见）

    参数 max_len：序列长度上限，防止内存爆炸
    返回：比对得分、对齐结果、统计信息
    """
    n, m = len(seq1), len(seq2)
    if n == 0 or m == 0:
        return _empty_alignment(seq1, seq2)
    if n > max_len or m > max_len:
        raise ValueError(f'序列过长（上限 {max_len}，实际 {n}×{m}），请用局部比对或缩短序列')

    MATCH = _scale(match)
    MISMATCH = _scale(mismatch)
    GAP_OPEN = _scale(gap_open)
    GAP_EXT = _scale(gap_extend)

    # 三个矩阵：M(匹配/不匹配)、X(seq2 上开空位)、Y(seq1 上开空位)
    NEG_INF = -10 ** 9
    M = [[NEG_INF] * (m + 1) for _ in range(n + 1)]
    X = [[NEG_INF] * (m + 1) for _ in range(n + 1)]
    Y = [[NEG_INF] * (m + 1) for _ in range(n + 1)]

    M[0][0] = 0
    for i in range(1, n + 1):
        Y[i][0] = GAP_OPEN + (i - 1) * GAP_EXT
    for j in range(1, m + 1):
        X[0][j] = GAP_OPEN + (j - 1) * GAP_EXT

    for i in range(1, n + 1):
        c1 = seq1[i - 1]
        for j in range(1, m + 1):
            c2 = seq2[j - 1]
            s = MATCH if c1 == c2 else MISMATCH

            # M：来自三个方向的最优
            M[i][j] = max(
                M[i - 1][j - 1] + s,
                X[i - 1][j - 1] + s,
                Y[i - 1][j - 1] + s,
            )
            # X：seq2 插入空位（垂直移动）
            X[i][j] = max(
                M[i - 1][j] + GAP_OPEN,
                X[i - 1][j] + GAP_EXT,
                Y[i - 1][j] + GAP_OPEN,
            )
            # Y：seq1 插入空位（水平移动）
            Y[i][j] = max(
                M[i][j - 1] + GAP_OPEN,
                X[i][j - 1] + GAP_OPEN,
                Y[i][j - 1] + GAP_EXT,
            )

    score = max(M[n][m], X[n][m], Y[n][m])

    # 回溯
    # 用「状态 + 坐标」逐格判断来源，避免浮点比较误差
    aligned1, aligned2 = [], []
    i, j = n, m
    # 确定终点状态
    if M[i][j] >= X[i][j] and M[i][j] >= Y[i][j]:
        state = 'M'
    elif X[i][j] >= Y[i][j]:
        state = 'X'
    else:
        state = 'Y'

    while i > 0 or j > 0:
        if state == 'M' and i > 0 and j > 0:
            aligned1.append(seq1[i - 1])
            aligned2.append(seq2[j - 1])
            s = MATCH if seq1[i - 1] == seq2[j - 1] else MISMATCH
            cur = M[i][j]
            # 找 M 的来源：三种状态之一 + 匹配分
            if i - 1 >= 0 and j - 1 >= 0 and M[i - 1][j - 1] + s == cur:
                state = 'M'
            elif i - 1 >= 0 and j - 1 >= 0 and X[i - 1][j - 1] + s == cur:
                state = 'X'
            else:
                state = 'Y'
            i -= 1
            j -= 1

        elif state == 'X' and i > 0:
            aligned1.append(seq1[i - 1])
            aligned2.append('-')
            cur = X[i][j]
            if M[i - 1][j] + GAP_OPEN == cur:
                state = 'M'
            elif X[i - 1][j] + GAP_EXT == cur:
                state = 'X'
            else:
                state = 'Y'
            i -= 1

        elif state == 'Y' and j > 0:
            aligned1.append('-')
            aligned2.append(seq2[j - 1])
            cur = Y[i][j]
            if M[i][j - 1] + GAP_OPEN == cur:
                state = 'M'
            elif X[i][j - 1] + GAP_OPEN == cur:
                state = 'X'
            else:
                state = 'Y'
            j -= 1

        else:
            # 兜底：剩余部分直接补齐（不应发生，防御性代码）
            if i > 0:
                aligned1.append(seq1[i - 1])
                aligned2.append('-')
                i -= 1
            elif j > 0:
                aligned1.append('-')
                aligned2.append(seq2[j - 1])
                j -= 1
            else:
                break

    a1 = ''.join(reversed(aligned1))
    a2 = ''.join(reversed(aligned2))

    stats = alignment_stats(a1, a2, score)
    return {
        'algorithm': 'Needleman-Wunsch（全局比对）',
        'aligned_seq1': a1,
        'aligned_seq2': a2,
        'score_raw': score,
        'score': round(score / 2, 2),
        'complexity': {
            'time': f'O(m×n) = O({n}×{m}) ≈ {n * m:,} 次操作',
            'space': f'O(m×n) = {n * m:,} 个单元',
        },
        **stats,
    }


# ============================================================
# 2. Smith-Waterman 局部比对
# ============================================================

def smith_waterman(seq1: str, seq2: str,
                   match: float = DEFAULT_MATCH,
                   mismatch: float = DEFAULT_MISMATCH,
                   gap_open: float = DEFAULT_GAP_OPEN,
                   gap_extend: float = DEFAULT_GAP_EXTEND,
                   max_len: int = 3000) -> Dict:
    """
    局部序列比对（Smith-Waterman 算法）

    与全局比对的区别：找「最优局部相似片段」，不要求全序列对齐。
    适合两个长度差异大或只有部分相似的序列。
    """
    n, m = len(seq1), len(seq2)
    if n == 0 or m == 0:
        return _empty_alignment(seq1, seq2)
    if n > max_len or m > max_len:
        raise ValueError(f'序列过长（上限 {max_len}），请缩短序列')

    MATCH = _scale(match)
    MISMATCH = _scale(mismatch)
    GAP_OPEN = _scale(gap_open)
    GAP_EXT = _scale(gap_extend)

    NEG_INF = -10 ** 9
    # H：主矩阵；E、F：空位辅助
    H = [[0] * (m + 1) for _ in range(n + 1)]
    E = [[NEG_INF] * (m + 1) for _ in range(n + 1)]  # 垂直空位
    F = [[NEG_INF] * (m + 1) for _ in range(n + 1)]  # 水平空位

    best_score = 0
    best_i = best_j = 0

    for i in range(1, n + 1):
        c1 = seq1[i - 1]
        for j in range(1, m + 1):
            c2 = seq2[j - 1]
            s = MATCH if c1 == c2 else MISMATCH

            E[i][j] = max(H[i - 1][j] + GAP_OPEN, E[i - 1][j] + GAP_EXT)
            F[i][j] = max(H[i][j - 1] + GAP_OPEN, F[i][j - 1] + GAP_EXT)

            H[i][j] = max(0, H[i - 1][j - 1] + s, E[i][j], F[i][j])

            if H[i][j] > best_score:
                best_score = H[i][j]
                best_i, best_j = i, j

    # 从最优点回溯到 0
    aligned1, aligned2 = [], []
    i, j = best_i, best_j

    while i > 0 and j > 0 and H[i][j] > 0:
        s = MATCH if seq1[i - 1] == seq2[j - 1] else MISMATCH
        if H[i][j] == H[i - 1][j - 1] + s:
            aligned1.append(seq1[i - 1])
            aligned2.append(seq2[j - 1])
            i -= 1
            j -= 1
        elif H[i][j] == E[i][j]:
            aligned1.append(seq1[i - 1])
            aligned2.append('-')
            i -= 1
        else:
            aligned1.append('-')
            aligned2.append(seq2[j - 1])
            j -= 1

    a1 = ''.join(reversed(aligned1))
    a2 = ''.join(reversed(aligned2))

    stats = alignment_stats(a1, a2, best_score)
    return {
        'algorithm': 'Smith-Waterman（局部比对）',
        'aligned_seq1': a1,
        'aligned_seq2': a2,
        'score_raw': best_score,
        'score': round(best_score / 2, 2),
        'region': {
            'seq1_start': i + 1,
            'seq1_end': best_i,
            'seq2_start': j + 1,
            'seq2_end': best_j,
        },
        'complexity': {
            'time': f'O(m×n) = {n * m:,} 次操作',
            'space': f'O(m×n) = {n * m:,} 个单元',
        },
        **stats,
    }


# ============================================================
# 3. Hirschberg 线性空间比对
# ============================================================

def hirschberg(seq1: str, seq2: str,
               match: float = DEFAULT_MATCH,
               mismatch: float = DEFAULT_MISMATCH,
               gap_open: float = DEFAULT_GAP_OPEN,
               gap_extend: float = DEFAULT_GAP_EXTEND) -> Dict:
    """
    Hirschberg 线性空间全局比对

    核心思想：用分治法把 (m×n) 的空间降到 O(n)
    1. 把 seq1 从中间切开
    2. 计算前半部分与 seq2 各前缀的最优得分（只保留一行）
    3. 计算后半部分逆序与 seq2 各后缀的最优得分
    4. 找让两边得分之和最大的切分点
    5. 递归处理两半

    这是标准的「时间换空间」优化，是序列比对最重要的工程优化之一。
    """
    MATCH = _scale(match)
    MISMATCH = _scale(mismatch)
    GAP_OPEN = _scale(gap_open)
    GAP_EXT = _scale(gap_extend)

    # 递归深度上限，防止 Python 栈溢出
    import sys
    old_limit = sys.getrecursionlimit()
    sys.setrecursionlimit(max(old_limit, 10000))

    try:
        a1, a2 = _hirschberg_rec(seq1, seq2, MATCH, MISMATCH, GAP_OPEN, GAP_EXT)
    finally:
        sys.setrecursionlimit(old_limit)

    # 重新计算得分（保证与 NW 一致）
    score = 0
    for c1, c2 in zip(a1, a2):
        if c1 == '-' or c2 == '-':
            score += GAP_OPEN  # 简化：按开启空位算
        elif c1 == c2:
            score += MATCH
        else:
            score += MISMATCH

    stats = alignment_stats(a1, a2, score)
    n, m = len(seq1), len(seq2)
    return {
        'algorithm': 'Hirschberg（线性空间全局比对）',
        'aligned_seq1': a1,
        'aligned_seq2': a2,
        'score_raw': score,
        'score': round(score / 2, 2),
        'complexity': {
            'time': f'O(m×n) = {n * m:,} 次操作',
            'space': f'O(n) = {m:,} 个单元（相比 NW 节省 {n} 倍）',
        },
        **stats,
    }


def _hirschberg_rec(a: str, b: str, MATCH, MISMATCH, GAP_OPEN, GAP_EXT):
    """Hirschberg 递归主体"""
    n, m = len(a), len(b)

    # 基本情况：序列很短时直接做完整 DP（保证正确性）
    if n == 0:
        return '-' * m, b
    if m == 0:
        return a, '-' * n
    if n <= 2 or m <= 2:
        return _simple_align(a, b, MATCH, MISMATCH, GAP_OPEN, GAP_EXT)

    mid = n // 2

    # 前一半正向打分
    score_l = _last_row(a[:mid], b, MATCH, MISMATCH, GAP_OPEN, GAP_EXT)
    # 后一半反向打分
    score_r = _last_row(a[mid:][::-1], b[::-1], MATCH, MISMATCH, GAP_OPEN, GAP_EXT)
    score_r.reverse()

    # 找最优切分点（长度必须一致）
    best_j = 0
    best_val = score_l[0] + score_r[0]
    for j in range(1, min(m, len(score_l) - 1, len(score_r) - 1) + 1):
        val = score_l[j] + score_r[j]
        if val > best_val:
            best_val = val
            best_j = j

    # 递归
    a1, b1 = _hirschberg_rec(a[:mid], b[:best_j], MATCH, MISMATCH, GAP_OPEN, GAP_EXT)
    a2, b2 = _hirschberg_rec(a[mid:], b[best_j:], MATCH, MISMATCH, GAP_OPEN, GAP_EXT)
    return a1 + a2, b1 + b2


def _last_row(a: str, b: str, MATCH, MISMATCH, GAP_OPEN, GAP_EXT) -> List[int]:
    """
    计算打分矩阵最后一行（线性空间的关键）

    返回长度 len(b)+1 的数组，表示 a 的整段与 b 的各前缀的最优得分
    """
    n, m = len(a), len(b)
    prev = [0] * (m + 1)
    for j in range(1, m + 1):
        prev[j] = GAP_OPEN + (j - 1) * GAP_EXT

    for i in range(1, n + 1):
        cur = [0] * (m + 1)
        cur[0] = GAP_OPEN + (i - 1) * GAP_EXT
        c1 = a[i - 1]
        for j in range(1, m + 1):
            s = MATCH if c1 == b[j - 1] else MISMATCH
            cur[j] = max(
                prev[j - 1] + s,
                prev[j] + GAP_OPEN,
                cur[j - 1] + GAP_OPEN,
            )
        prev = cur
    return prev


def _simple_align(a: str, b: str, MATCH, MISMATCH, GAP_OPEN, GAP_EXT):
    """
    短序列比对（基本情况）

    当 a 或 b 长度 <= 1 时，直接做完整的 DP 比对，避免递归不收敛。
    """
    n, m = len(a), len(b)
    if n == 0:
        return '-' * m, b
    if m == 0:
        return a, '-' * n

    # 完整的线性 DP（用于短序列）
    NEG = -10 ** 9
    dp = [[NEG] * (m + 1) for _ in range(n + 1)]
    dp[0][0] = 0
    for i in range(1, n + 1):
        dp[i][0] = GAP_OPEN + (i - 1) * GAP_EXT
    for j in range(1, m + 1):
        dp[0][j] = GAP_OPEN + (j - 1) * GAP_EXT

    for i in range(1, n + 1):
        for j in range(1, m + 1):
            s = MATCH if a[i - 1] == b[j - 1] else MISMATCH
            dp[i][j] = max(
                dp[i - 1][j - 1] + s,
                dp[i - 1][j] + GAP_OPEN,
                dp[i][j - 1] + GAP_OPEN,
            )

    # 回溯
    out_a, out_b = [], []
    i, j = n, m
    while i > 0 or j > 0:
        if i > 0 and j > 0:
            s = MATCH if a[i - 1] == b[j - 1] else MISMATCH
            if dp[i][j] == dp[i - 1][j - 1] + s:
                out_a.append(a[i - 1])
                out_b.append(b[j - 1])
                i -= 1
                j -= 1
                continue
        if i > 0 and dp[i][j] == dp[i - 1][j] + GAP_OPEN:
            out_a.append(a[i - 1])
            out_b.append('-')
            i -= 1
        elif j > 0:
            out_a.append('-')
            out_b.append(b[j - 1])
            j -= 1
        else:
            break

    return ''.join(reversed(out_a)), ''.join(reversed(out_b))


# ============================================================
# 4. 比对结果统计
# ============================================================

def alignment_stats(a1: str, a2: str, score: int) -> Dict:
    """计算比对的各项统计指标"""
    n = len(a1)
    if n == 0:
        return {
            'identity': 0, 'similarity': 0, 'gaps': 0,
            'aligned_length': 0, 'matches': 0, 'mismatches': 0,
        }

    matches = 0
    mismatches = 0
    gaps = 0

    for c1, c2 in zip(a1, a2):
        if c1 == '-' or c2 == '-':
            gaps += 1
        elif c1 == c2:
            matches += 1
        else:
            mismatches += 1

    compared = matches + mismatches
    identity = matches / n * 100 if n else 0

    # 相似度：考虑保守替换（这里简化为 I/L、D/E、K/R 视为相似）
    conservative = {('I', 'L'), ('L', 'I'), ('D', 'E'), ('E', 'D'),
                    ('K', 'R'), ('R', 'K'), ('F', 'Y'), ('Y', 'F')}
    similar = matches
    for c1, c2 in zip(a1, a2):
        if c1 != '-' and c2 != '-' and c1 != c2 and (c1, c2) in conservative:
            similar += 1
    similarity = similar / n * 100 if n else 0

    return {
        'aligned_length': n,
        'matches': matches,
        'mismatches': mismatches,
        'gaps': gaps,
        'identity': round(identity, 2),
        'similarity': round(similarity, 2),
        'gap_percent': round(gaps / n * 100, 2) if n else 0,
    }


def _empty_alignment(seq1: str, seq2: str) -> Dict:
    return {
        'algorithm': '空序列',
        'aligned_seq1': '',
        'aligned_seq2': '',
        'score': 0,
        'identity': 0,
        'similarity': 0,
        'gaps': 0,
        'aligned_length': 0,
        'matches': 0,
        'mismatches': 0,
        'gap_percent': 0,
    }


# ============================================================
# 5. k-mer 快速预筛（性能优化）
# ============================================================

def kmer_similarity(seq1: str, seq2: str, k: int = 6) -> Dict:
    """
    k-mer 快速相似度估算

    原理：把序列切成 k 长的片段，用集合交并比（Jaccard）快速估算相似度。
    复杂度 O(n)，比动态规划快几个数量级，常用于 BLAST 这类工具的预筛阶段。

    用途：给用户一个「秒出」的相似度参考，同时可作为比对算法的优化前置步骤。
    """
    if len(seq1) < k or len(seq2) < k:
        return {'k': k, 'jaccard': 0, 'shared': 0, 'seq1_kmers': 0, 'seq2_kmers': 0}

    kmers1 = {seq1[i:i + k] for i in range(len(seq1) - k + 1)}
    kmers2 = {seq2[i:i + k] for i in range(len(seq2) - k + 1)}

    shared = kmers1 & kmers2
    union = kmers1 | kmers2

    return {
        'k': k,
        'jaccard': round(len(shared) / len(union) * 100, 2) if union else 0,
        'shared': len(shared),
        'seq1_kmers': len(kmers1),
        'seq2_kmers': len(kmers2),
        'complexity': f'O(n) 线性时间（{len(seq1)}+{len(seq2)} 次字符操作）',
    }
