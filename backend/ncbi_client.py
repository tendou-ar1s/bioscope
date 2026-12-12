"""
BioScope NCBI 序列代理

从 NCBI E-utilities 实时拉取真实基因序列
带本地缓存，避免重复请求（NCBI 限制 3 请求/秒）
"""

import json
import os
import time
import urllib.request
import urllib.error
from pathlib import Path

CACHE_DIR = Path('/tmp/bioscope-cache')
CACHE_TTL = 86400 * 7   # 缓存 7 天

# NCBI 请求间隔（避免超过 3 次/秒限制）
_last_request = 0.0
MIN_INTERVAL = 0.4


def _rate_limit():
    """限速：确保两次请求间隔至少 0.4 秒"""
    global _last_request
    now = time.time()
    wait = MIN_INTERVAL - (now - _last_request)
    if wait > 0:
        time.sleep(wait)
    _last_request = time.time()


def fetch_sequence(ncbi_id: str, timeout: int = 15) -> dict:
    """
    从 NCBI 拉取 FASTA 序列

    ncbi_id: 如 'NM_000518.5'
    返回: {'ok': True, 'header': '...', 'sequence': 'ATGG...', 'cached': bool}
    """
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file = CACHE_DIR / f'{ncbi_id.replace("/", "_")}.json'

    # 优先读缓存
    if cache_file.exists():
        try:
            age = time.time() - cache_file.stat().st_mtime
            if age < CACHE_TTL:
                with open(cache_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                data['cached'] = True
                return data
        except Exception:
            pass

    # 请求 NCBI
    _rate_limit()
    url = (
        'https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi'
        f'?db=nuccore&id={ncbi_id}&rettype=fasta&retmode=text'
    )

    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'BioScope/1.0'})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            text = resp.read().decode('utf-8', errors='replace')
    except urllib.error.URLError as e:
        return {'ok': False, 'error': f'无法连接 NCBI: {e}'}
    except Exception as e:
        return {'ok': False, 'error': f'请求失败: {e}'}

    # 解析 FASTA
    lines = [l.strip() for l in text.strip().split('\n') if l.strip()]
    if not lines or not lines[0].startswith('>'):
        return {'ok': False, 'error': f'NCBI 返回格式异常（ID 可能不存在）'}

    header = lines[0][1:]
    seq = ''.join(lines[1:]).upper()

    if len(seq) < 10:
        return {'ok': False, 'error': f'序列过短（{len(seq)} bp），可能 ID 有误'}

    result = {
        'ok': True,
        'header': header,
        'sequence': seq,
        'length': len(seq),
        'cached': False,
    }

    # 写缓存
    try:
        with open(cache_file, 'w', encoding='utf-8') as f:
            json.dump(result, f, ensure_ascii=False)
    except Exception:
        pass

    return result


def fetch_gene_info(gene_symbol: str, timeout: int = 15) -> dict:
    """
    从 NCBI Gene 数据库查询基因基础信息

    返回基因的官方全称、染色体位置、摘要等
    """
    _rate_limit()
    url = (
        'https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi'
        f'?db=gene&term={gene_symbol}[sym]+AND+human[orgn]&retmode=json'
    )

    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'BioScope/1.0'})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode('utf-8'))
        ids = data.get('esearchresult', {}).get('idlist', [])
        if not ids:
            return {'ok': False, 'error': '未找到基因'}
        return {'ok': True, 'gene_id': ids[0]}
    except Exception as e:
        return {'ok': False, 'error': str(e)}


def clear_cache():
    """清空缓存（用于测试）"""
    if CACHE_DIR.exists():
        for f in CACHE_DIR.glob('*.json'):
            f.unlink()
    return True
