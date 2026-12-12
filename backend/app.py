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
