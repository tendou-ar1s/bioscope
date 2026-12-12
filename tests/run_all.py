"""
BioScope 完整回归测试

一次跑完所有验证：
1. 算法单元测试
2. API 全功能测试（本地 + 线上）
3. 数据质量深度检查
4. 前端浏览器测试
5. 移动端测试
"""

import os
import sys
import subprocess
from pathlib import Path

ROOT = Path(__file__).parent.parent
PY = sys.executable

results = []


def run(name, cmd, cwd=None, timeout=600):
    print()
    print('█' * 72)
    print('  ' + name)
    print('█' * 72)
    try:
        p = subprocess.run(
            cmd, cwd=cwd or str(ROOT), timeout=timeout,
            capture_output=True, text=True, encoding='utf-8', errors='replace',
        )
        out = (p.stdout or '') + (p.stderr or '')
        # 只打印尾部（避免刷屏）
        lines = out.strip().split('\n')
        if len(lines) > 45:
            print('\n'.join(lines[:8]))
            print('  ... (省略 %d 行) ...' % (len(lines) - 20))
            print('\n'.join(lines[-12:]))
        else:
            print(out)
        results.append((name, p.returncode == 0))
        return p.returncode == 0
    except subprocess.TimeoutExpired:
        print('  ❌ 超时')
        results.append((name, False))
        return False
    except Exception as e:
        print('  ❌ 执行失败: %s' % e)
        results.append((name, False))
        return False


print('=' * 72)
print('  BioScope 完整回归测试')
print('=' * 72)

# 1. 算法单元测试
run('1. 算法正确性单元测试', [PY, 'tests/test_algorithms.py'])

# 2. API 全功能（本地）
run('2. API 全功能测试（本地）',
    [PY, 'tests/verify_all.py', 'http://127.0.0.1:5001'])

# 3. 数据质量
run('3. 数据质量深度检查',
    [PY, 'tests/test_data_quality.py', 'http://127.0.0.1:5001'])

# 4. 前端浏览器
run('4. 前端浏览器测试',
    ['node', 'tests/test_frontend.js', 'http://127.0.0.1:5001'])

# 5. 移动端 + 线上
run('5. 移动端与线上环境',
    ['node', 'tests/test_mobile_live.js'])

# 6. API 全功能（线上）
run('6. API 全功能测试（线上）',
    [PY, 'tests/verify_all.py', 'http://47.99.114.48/bioscope'])

# ============================================================
print()
print('=' * 72)
print('  总结')
print('=' * 72)

passed = sum(1 for _, ok in results if ok)
failed = len(results) - passed

for name, ok in results:
    print('  %s %s' % ('✅' if ok else '❌', name))

print()
print('  %d / %d 组测试通过' % (passed, len(results)))
print('=' * 72)

sys.exit(0 if failed == 0 else 1)
