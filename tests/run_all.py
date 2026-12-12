"""
遗传风险计算器 — 完整回归测试
"""

import os
import sys
import subprocess
from pathlib import Path

ROOT = Path(__file__).parent.parent
PY = sys.executable

results = []


def run(name, cmd, timeout=300):
    print()
    print('█' * 70)
    print('  ' + name)
    print('█' * 70)
    try:
        p = subprocess.run(cmd, cwd=str(ROOT), timeout=timeout,
                           capture_output=True, text=True,
                           encoding='utf-8', errors='replace')
        out = (p.stdout or '') + (p.stderr or '')
        lines = out.strip().split('\n')
        if len(lines) > 40:
            print('\n'.join(lines[:5]))
            print('  ... (省略 %d 行) ...' % (len(lines) - 15))
            print('\n'.join(lines[-10:]))
        else:
            print(out)
        results.append((name, p.returncode == 0))
        return p.returncode == 0
    except subprocess.TimeoutExpired:
        print('  ❌ 超时')
        results.append((name, False))
        return False


print('=' * 70)
print('  遗传风险计算器 — 回归测试')
print('=' * 70)

run('1. 遗传风险计算正确性', [PY, 'tests/test_genetic_risk.py'])
run('2. 遗传风险 API（本地）', [PY, 'tests/verify_risk_api.py', 'http://127.0.0.1:5001'])

print()
print('=' * 70)
print('  总结')
print('=' * 70)

passed = sum(1 for _, ok in results if ok)
for name, ok in results:
    print('  %s %s' % ('✅' if ok else '❌', name))

print()
print('  %d / %d 组通过' % (passed, len(results)))
print('=' * 70)

sys.exit(0 if passed == len(results) else 1)
