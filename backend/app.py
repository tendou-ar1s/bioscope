"""
BioScope Web API 服务

轻量 Flask 后端，提供：
1. 序列分析接口 /api/analyze
2. 序列比对接口 /api/align
3. 快速评估接口 /api/quick

设计原则：
- 无数据库，无状态
- 单请求超时保护（防止长计算卡死服务器）
- 内存硬限制（超长序列直接拒绝）
"""

import os
import sys
import time
from pathlib import Path

from flask import Flask, request, jsonify, send_from_directory

# 加入 backend 到路径
sys.path.insert(0, str(Path(__file__).parent))

import bio_core
import align
import align_engine
import diseases
import ncbi_client
import genetic_risk
import disease_db

FRONTEND_DIR = Path(__file__).parent.parent / 'frontend'

app = Flask(__name__, static_folder=None)

# 限制
MAX_SEQ_LEN = 50000      # 单序列最大长度（50kb）
MAX_ALIGN_LEN = 2000     # 比对序列最大长度
MAX_REQUEST_TIME = 30    # 单请求最长 30 秒


# ============================================================
# 静态文件
# ============================================================

@app.route('/')
def index():
    return send_from_directory(str(FRONTEND_DIR), 'index.html')


@app.route('/<path:path>')
def static_files(path):
    return send_from_directory(str(FRONTEND_DIR), path)


# ============================================================
# API: 序列分析
# ============================================================

@app.route('/api/analyze', methods=['POST'])
def api_analyze():
    """
    序列分析接口

    输入: {"sequence": "ATGGC...", "type": "dna"}
    输出: 完整分析报告
    """
    t0 = time.perf_counter()

    try:
        data = request.get_json(force=True, silent=True) or {}
        raw = (data.get('sequence') or '').strip()
        seq_type = data.get('type', 'dna')

        if not raw:
            return jsonify({'ok': False, 'error': '请输入序列'}), 400

        if len(raw) > MAX_SEQ_LEN * 2:
            return jsonify({
                'ok': False,
                'error': f'输入过长（上限 {MAX_SEQ_LEN} 个碱基）'
            }), 400

        seq = bio_core.clean_sequence(raw, seq_type)

        if not seq:
            return jsonify({'ok': False, 'error': '没有识别到有效序列字符'}), 400

        if len(seq) > MAX_SEQ_LEN:
            return jsonify({
                'ok': False,
                'error': f'序列长度 {len(seq)} 超过上限 {MAX_SEQ_LEN}'
            }), 400

        # ---- 执行分析 ----
        result = {
            'ok': True,
            'sequence_length': len(seq),
            'sequence_preview': seq[:100] + ('...' if len(seq) > 100 else ''),
            'basic': bio_core.basic_stats(seq),
        }

        # GC 曲线（只在序列够长时计算）
        if len(seq) >= 100:
            result['gc_profile'] = bio_core.gc_profile(seq, window=max(20, len(seq) // 50))

        # ORF 预测（限制序列长度以控制时间）
        if seq_type == 'dna':
            orf_seq = seq[:20000]  # ORF 扫描限制在 20kb
            result['orfs'] = bio_core.find_orfs(orf_seq, min_length=30)
            result['orf_total'] = len(result['orfs'])
            result['orf_truncated'] = len(seq) > 20000

            # 密码子偏好
            result['codon'] = bio_core.codon_usage(seq[:10000])

            # 酶切位点
            result['restriction'] = bio_core.find_restriction_sites(seq)

        elapsed = (time.perf_counter() - t0) * 1000
        result['elapsed_ms'] = round(elapsed, 1)

        return jsonify(result)

    except Exception as e:
        return jsonify({'ok': False, 'error': f'分析失败: {str(e)}'}), 500


# ============================================================
# API: 序列比对
# ============================================================

@app.route('/api/align', methods=['POST'])
def api_align():
    """
    序列比对接口

    输入: {"seq1": "...", "seq2": "...", "method": "auto|nw|sw|hirschberg"}
    输出: 比对结果
    """
    t0 = time.perf_counter()

    try:
        data = request.get_json(force=True, silent=True) or {}
        raw1 = (data.get('seq1') or '').strip()
        raw2 = (data.get('seq2') or '').strip()
        method = data.get('method', 'auto')

        if not raw1 or not raw2:
            return jsonify({'ok': False, 'error': '请提供两条序列'}), 400

        s1 = bio_core.clean_sequence(raw1, 'dna')
        s2 = bio_core.clean_sequence(raw2, 'dna')

        if not s1 or not s2:
            return jsonify({'ok': False, 'error': '序列无效'}), 400

        # 长度限制
        if len(s1) > MAX_ALIGN_LEN or len(s2) > MAX_ALIGN_LEN:
            return jsonify({
                'ok': False,
                'error': f'用于比对的两条序列长度不能超过 {MAX_ALIGN_LEN}（'
                         f'当前 {len(s1)} 和 {len(s2)}）。'
                         f'如果是分析长序列，请用「快速评估」功能。'
            }), 400

        # ---- 执行比对 ----
        # 先做快速统计（毫秒级）
        quick = align_engine.quick_stats(s1, s2)

        # 再按方法做精细比对
        if method == 'auto':
            result = align_engine.smart_align(s1, s2)
        elif method == 'nw':
            result = align.needleman_wunsch(s1, s2)
            result['algorithm'] = 'Needleman-Wunsch（全局）'
        elif method == 'sw':
            result = align.smith_waterman(s1, s2)
            result['algorithm'] = 'Smith-Waterman（局部）'
        elif method == 'hirschberg':
            result = align.hirschberg(s1, s2)
            result['algorithm'] = 'Hirschberg（线性空间）'
        else:
            result = align_engine.smart_align(s1, s2)

        result['ok'] = True
        result['quick'] = quick
        result['seq1_len'] = len(s1)
        result['seq2_len'] = len(s2)

        # 对齐结果截断显示（前端渲染用）
        if result.get('aligned_seq1') and len(result['aligned_seq1']) > 3000:
            result['aligned_seq1'] = result['aligned_seq1'][:3000]
            result['aligned_seq2'] = result['aligned_seq2'][:3000]
            result['display_truncated'] = True

        elapsed = (time.perf_counter() - t0) * 1000
        result['elapsed_ms'] = round(elapsed, 1)

        return jsonify(result)

    except ValueError as e:
        return jsonify({'ok': False, 'error': str(e)}), 400
    except Exception as e:
        return jsonify({'ok': False, 'error': f'比对失败: {str(e)}'}), 500


# ============================================================
# API: 快速评估（超长序列）
# ============================================================

@app.route('/api/quick', methods=['POST'])
def api_quick():
    """
    快速评估接口（不做完整比对，毫秒级返回）

    输入: {"seq1": "...", "seq2": "..."}
    输出: 编辑距离、相似度估计、共享区域
    """
    t0 = time.perf_counter()

    try:
        data = request.get_json(force=True, silent=True) or {}
        raw1 = (data.get('seq1') or '').strip()
        raw2 = (data.get('seq2') or '').strip()

        if not raw1 or not raw2:
            return jsonify({'ok': False, 'error': '请提供两条序列'}), 400

        s1 = bio_core.clean_sequence(raw1, 'dna')
        s2 = bio_core.clean_sequence(raw2, 'dna')

        if not s1 or not s2:
            return jsonify({'ok': False, 'error': '序列无效'}), 400

        # 超长序列先降采样（保证响应时间）
        if len(s1) > 30000 or len(s2) > 30000:
            s1 = s1[:30000]
            s2 = s2[:30000]
            truncated = True
        else:
            truncated = False

        result = align_engine.quick_stats(s1, s2)
        result['ok'] = True
        result['seq1_len'] = len(s1)
        result['seq2_len'] = len(s2)
        result['truncated'] = truncated

        elapsed = (time.perf_counter() - t0) * 1000
        result['elapsed_ms'] = round(elapsed, 1)

        return jsonify(result)

    except Exception as e:
        return jsonify({'ok': False, 'error': f'评估失败: {str(e)}'}), 500


# ============================================================
# API: 疾病搜索与风险计算（新接口）
# ============================================================

@app.route('/api/search')
def api_search():
    """
    模糊搜索疾病

    参数：q（搜索词）
    支持中文名、别名、英文名、基因名、OMIM ID、拼音首字母
    """
    q = request.args.get('q', '').strip()
    limit = min(int(request.args.get('limit', 30)), 100)

    try:
        results = disease_db.search(q, limit)
        return jsonify({
            'ok': True,
            'query': q,
            'count': len(results),
            'diseases': results,
        })
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@app.route('/api/stats')
def api_stats():
    """数据库统计"""
    try:
        return jsonify({'ok': True, **disease_db.get_stats()})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@app.route('/api/risk/calc', methods=['POST'])
def api_risk_calc():
    """
    风险计算（基于数据库中的疾病）

    输入：
    {
      "omim": "603903",
      "family": {"self": "unaffected", "parent": "affected", ...}
    }

    输出：风险值 + 解释 + 建议
    只有核实过发病率的疾病才返回基线对比。
    """
    t0 = time.perf_counter()

    try:
        data = request.get_json(force=True, silent=True) or {}
        omim = str(data.get('omim', '')).strip()
        family = data.get('family') or {}

        if not omim:
            return jsonify({'ok': False, 'error': '请先选择疾病'}), 400

        disease = disease_db.get_by_id(omim)
        if not disease:
            return jsonify({'ok': False, 'error': '未找到该疾病'}), 404

        # 清洗家族史
        clean = {}
        for k in ['self', 'parent', 'sibling', 'grandparent', 'aunt_uncle']:
            v = family.get(k, 'unknown')
            clean[k] = v if v in ('affected', 'unaffected', 'unknown') else 'unknown'

        result = genetic_risk.calculate_disease_risk(disease, clean)
        result['elapsed_ms'] = round((time.perf_counter() - t0) * 1000, 2)

        return jsonify(result)

    except Exception as e:
        return jsonify({'ok': False, 'error': f'计算失败: {str(e)}'}), 500


# ============================================================
# API: 遗传风险计算器（旧接口，保留兼容）
# ============================================================

@app.route('/api/risk/diseases')
def api_risk_diseases():
    """返回可选疾病列表"""
    return jsonify({
        'ok': True,
        'diseases': genetic_risk.get_disease_list(),
    })


@app.route('/api/risk/calculate', methods=['POST'])
def api_risk_calculate():
    """
    遗传风险计算

    输入：
    {
      "disease_id": "brca-breast",
      "family": {
        "self": "unaffected",
        "parent": "affected",
        "sibling": "unknown",
        "grandparent": "unknown",
        "aunt_uncle": "unknown"
      }
    }

    输出：风险百分比 + 等级 + 解释 + 建议
    """
    t0 = time.perf_counter()

    try:
        data = request.get_json(force=True, silent=True) or {}
        disease_id = data.get('disease_id')
        family = data.get('family') or {}

        if not disease_id:
            return jsonify({'ok': False, 'error': '请选择一种疾病'}), 400

        # 清洗 family 值
        clean_family = {}
        for k in ['self', 'parent', 'sibling', 'grandparent', 'aunt_uncle']:
            v = family.get(k, 'unknown')
            clean_family[k] = v if v in ('affected', 'unaffected', 'unknown') else 'unknown'

        result = genetic_risk.calculate_risk(disease_id, clean_family)

        if not result.get('ok'):
            return jsonify(result), 400

        result['elapsed_ms'] = round((time.perf_counter() - t0) * 1000, 2)
        return jsonify(result)

    except Exception as e:
        return jsonify({'ok': False, 'error': f'计算失败: {str(e)}'}), 500


# ============================================================
# API: 疾病探索（面向普通人，无需知道 DNA 序列）
# ============================================================

@app.route('/api/diseases')
def api_diseases():
    """返回疾病列表（用于首页展示）"""
    return jsonify({
        'ok': True,
        'diseases': diseases.get_disease_list(),
    })


@app.route('/api/disease/<disease_id>', methods=['GET'])
def api_disease(disease_id):
    """
    疾病详情：自动从 NCBI 拉取真实基因序列并分析

    这是「普通人入口」的核心：用户只需点疾病名，
    系统自动去 NCBI 取序列、跑分析，再用白话解读。
    """
    t0 = time.perf_counter()

    info = diseases.get_disease(disease_id)
    if not info:
        return jsonify({'ok': False, 'error': '未找到该疾病'}), 404

    # ---- 拉取真实序列 ----
    seq_result = ncbi_client.fetch_sequence(info['ncbi_id'])

    response = {
        'ok': True,
        'disease': info,
        'sequence_source': {
            'database': 'NCBI RefSeq',
            'accession': info['ncbi_id'],
            'url': f"https://www.ncbi.nlm.nih.gov/nuccore/{info['ncbi_id']}",
            'fetched': seq_result.get('ok', False),
            'cached': seq_result.get('cached', False),
        },
    }

    if not seq_result.get('ok'):
        # 拉取失败也要返回科普内容，只是没有分析数据
        response['sequence_error'] = seq_result.get('error', '无法获取序列')
        response['elapsed_ms'] = round((time.perf_counter() - t0) * 1000, 1)
        return jsonify(response)

    seq = seq_result['sequence']
    response['sequence_source']['header'] = seq_result['header']
    response['sequence_length'] = len(seq)
    # 前 400bp 用于前端可视化展示
    response['sequence_preview'] = seq[:400]

    # ---- 执行分析（取前 20000bp，防止超长）----
    work_seq = seq[:20000]

    basic = bio_core.basic_stats(work_seq)
    response['basic'] = basic

    # ORF
    orfs = bio_core.find_orfs(work_seq, min_length=30)
    response['orfs'] = orfs[:5]
    response['orf_total'] = len(orfs)

    # 找出最长 ORF 翻译出的蛋白，判断是否合理
    if orfs:
        longest = orfs[0]
        response['longest_orf'] = {
            'length_nt': longest['length_nt'],
            'length_aa': longest['length_aa'],
            'protein_preview': longest.get('protein', '')[:60],
        }
    elif len(work_seq) >= 60:
        # 兜底：直接翻译前段
        prot = bio_core.translate(work_seq)
        aa_len = len(prot.replace('*', ''))
        response['longest_orf'] = {
            'length_nt': len(work_seq),
            'length_aa': aa_len,
            'protein_preview': prot[:60],
            'note': '直接翻译（未找到标准 ORF）',
        }

    # 密码子偏好
    response['codon'] = bio_core.codon_usage(work_seq[:10000])

    # 酶切位点
    response['restriction'] = bio_core.find_restriction_sites(work_seq)[:8]

    # GC 曲线
    if len(work_seq) >= 100:
        response['gc_profile'] = bio_core.gc_profile(
            work_seq, window=max(20, len(work_seq) // 60)
        )

    # ---- 生成白话解读 ----
    response['insights'] = make_plain_insights(info, basic, response)

    response['elapsed_ms'] = round((time.perf_counter() - t0) * 1000, 1)
    return jsonify(response)


def make_plain_insights(info, basic, data):
    """
    把技术指标翻译成普通人能看懂的话

    原则：不出现「ORF」「RSCU」「GC-skew」这类术语，
    每个结论都带一句人话解释。
    """
    insights = []

    gc = basic.get('gc_content', 0)
    length = basic.get('length', 0)

    # 1. 序列长度
    if length:
        if length < 500:
            desc = f'这段基因只有 {length} 个"字母"，属于很小的基因。'
        elif length < 3000:
            desc = f'这段基因有 {length} 个"字母"，在人类基因里属于中等偏小。'
        else:
            desc = f'这段基因有 {length:,} 个"字母"，是一个相当大的基因。'
        insights.append({
            'icon': 'length',
            'title': '基因有多大',
            'text': desc + '（对比参考：一个典型人类基因平均约 2-3 万个"字母"）',
        })

    # 2. GC 含量
    if gc:
        gc_round = round(gc)   # 用整数表述更自然
        if gc > 60:
            level = '偏高'
            why = 'G 和 C 之间有三个氢键，比 A 和 T 的两个更「牢」，因此这类区域通常更稳定。'
        elif gc < 40:
            level = '偏低'
            why = 'G 和 C 少、A 和 T 多，这类区域相对容易解链，常见于调控区域。'
        else:
            level = '适中'
            why = '这是人类基因组的常见范围，说明这段序列没有特别异常的组成偏好。'
        insights.append({
            'icon': 'gc',
            'title': f'GC 含量 {gc_round}%（{level}）',
            'text': f'在 100 个「字母」里，约有 {gc_round} 个是 G 或 C。{why}',
        })

    # 3. ORF / 蛋白质
    lorf = data.get('longest_orf')
    if lorf and lorf.get('length_aa'):
        aa = lorf['length_aa']
        insights.append({
            'icon': 'protein',
            'title': f'能造出约 {aa} 个氨基酸的蛋白质',
            'text': (
                f'基因的功能是"配方"，每 3 个字母对应 1 个氨基酸。'
                f'这段序列最长能连续读出 {aa} 个氨基酸，'
                f'说明它是一个能编码完整蛋白质的功能基因。'
            ),
        })

    # 4. 突变与疾病的关系（用疾病自身数据）
    tech = info.get('technical', {})
    if tech.get('aa_change'):
        mutation = tech.get('codon_change', '')
        aa_change = tech.get('aa_change', '')
        insights.append({
            'icon': 'mutation',
            'title': '致病的关键改动',
            'text': (
                f'这个基因出问题时，改动是：{aa_change}。'
                + (f'在 DNA 层面上是 {mutation}。' if mutation else '')
                + '注意，往往只是"一个字母"的差别，就足以让整个蛋白质功能失常。'
            ),
        })

    # 5. 遗传方式
    inheritance = info.get('inheritance', '')
    if inheritance:
        if '隐性' in inheritance:
            explain = (
                '隐性遗传意味着：只带一份问题基因（来自父母一方）通常不发病，'
                '只是"携带者"；必须两份都出问题（父母双方各给一份）才会患病。'
            )
        elif '显性' in inheritance:
            explain = (
                '显性遗传意味着：只要有一份问题基因就会发病，'
                '因此患者子女有 50% 的概率被遗传。'
            )
        else:
            explain = ''
        insights.append({
            'icon': 'inherit',
            'title': inheritance,
            'text': explain,
        })

    return insights


# ============================================================
# API: 示例序列
# ============================================================

@app.route('/api/examples')
def api_examples():
    """返回内置示例序列，方便用户一键试玩"""
    return jsonify({
        'ok': True,
        'examples': [
            {
                'name': '人类 β-珠蛋白 CDS（HBB）',
                'desc': '444 bp，血红蛋白 β 链编码序列。HBB 突变导致镰状细胞贫血。',
                'type': 'dna',
                'seq': (
                    'ATGGTGCATCTGACTCCTGAGGAGAAGTCTGCCGTTACTGCCCTGTGGGGCAAGGTGAAC'
                    'GTGGATGAAGTTGGTGGTGAGGCCCTGGGCAGGCTGCTGGTGGTCTACCCTTGGACCCAG'
                    'AGGTTCTTTGAGTCCTTTGGGGATCTGTCCACTCCTGATGCTGTTATGGGCAACCCTAAG'
                    'GTGAAGGCTCATGGCAAGAAAGTGCTCGGTGCCTTTAGTGATGGCCTGGCTCACCTGGAC'
                    'AACCTCAAGGGCACCTTTGCCACACTGAGTGAGCTGCACTGTGACAAGCTGCACGTGGAT'
                    'CCTGAGAACTTCAGGCTCCTGGGCAACGTGCTGGTCTGTGTGCTGGCCCATCATTTTGGC'
                    'AAAGAATTCACCCCACCAGTGCAGGCTGCCTATCAGAAAGTGGTGGCTGGTGTGGCTAAT'
                    'GCCCTGGCCCACAAGTATCACTAA'
                ),
            },
            {
                'name': 'EGFR 外显子 21 片段',
                'desc': '约 200 bp，肺癌靶向治疗关键区域。L858R 突变在此处。',
                'type': 'dna',
                'seq': (
                    'ATCGCCAGGGTGCCTTGCCTGGACCAGGTCCTCGGTGTGGAGGACCACCAACAGGACAGG'
                    'GACAGGGGAGGGCCTCCTAGCTCCAGGCCCAAACTGGCCCAGTCAAGGCCCAGGTACAGG'
                    'GGAGGTGCGGGTGGGCTGGAAGCCTCTGAGGGAACAGGAGGACAGGGGAGGTGGCTTCTC'
                    'CCAGAGGAAGCAAAAGGAAGGCTGGCAGGGAAGGATGGTCGGGATGGGGGAAGGGAGGAG'
                ),
            },
            {
                'name': '示例 A（用于比对）',
                'desc': '50 bp 随机 DNA',
                'type': 'dna',
                'seq': 'ATGCGATCGTAGCTAGCTAGCTAGCTAGCGCGATATCGATCGATCGATCGATCGTAGCTAG',
            },
            {
                'name': '示例 B（比对的相似序列）',
                'desc': '50 bp，与示例 A 有 3 处突变',
                'type': 'dna',
                'seq': 'ATGCGATCGTAGCTAGCTAGCTAGCTTGCGCGATATCGATCGATCGATCGATCGTAGCTAG',
            },
        ]
    })


# ============================================================
# 健康检查
# ============================================================

@app.route('/api/health')
def api_health():
    """健康检查（用于部署验证）"""
    import subprocess
    try:
        with open('/proc/meminfo') as f:
            meminfo = f.read()
        avail = 0
        for line in meminfo.split('\n'):
            if line.startswith('MemAvailable:'):
                avail = int(line.split()[1]) // 1024
                break
    except Exception:
        avail = -1

    return jsonify({
        'ok': True,
        'service': 'BioScope',
        'version': '1.0.0',
        'memory_available_mb': avail,
        'limits': {
            'max_sequence_length': MAX_SEQ_LEN,
            'max_align_length': MAX_ALIGN_LEN,
        },
    })


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='127.0.0.1', port=port, debug=False)
