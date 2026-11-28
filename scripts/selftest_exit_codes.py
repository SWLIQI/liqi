#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""退出码五态回归（v6.20.1 · U07）

治的病：**退出码是门禁与调用方之间唯一的机器接口，却从来没有一条断言保护它。**
6.20.0 里 `audit_project.py` 用 2 同时表示「只有 warning」和「输入不可读」：
调用方看到 2，分不清该去补参数还是接受交付；CI 里也分不清「要人看」和「配置错」。
这个重载活了十几个版本没人发现——因为**没有任何一条自测断言过退出码**。

本脚本把五态钉成回归锁：
  0  全查全过（error / warning / 未查 全 0）
  1  有 error（阻断）
  2  用法错误 / 输入不可读（配置面）
  3  无 E、无未查，但有 warning（可交付，建议处理）
  4  无 E，但有未查 / 不适用（没查完 —— 未查 ≠ 通过）

优先级：E > 未查 > warning > 0。有 E 时别的都不重要；没查完不能说「可交付」。

覆盖：
  X1  不存在的文件            → rc=2（不是 4：读不到文件是配置面，不是「没查完」）
  X2  空参数                  → rc=2
  X3  A2 裸调用（10+ 未查）   → rc=4 且结果行带「未查」
  X4  A2 --auto（全查全过）   → rc=0
  X5  E01S02 --auto（2 W + 未查）→ rc=4（不是 3：未查比 warning 优先）
  X6  同上，rc 与「结果行」必须自洽（不许 rc=0 而结果行带 warning）

用法：python scripts/selftest_exit_codes.py
退出码：0 = 全过；1 = 有败
"""
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
P = sys.executable
AP = os.path.join(HERE, 'audit_project.py')
A2 = os.path.join(ROOT, 'examples', '黄金样例_A2_夜巡', '包.md')
E01 = os.path.join(ROOT, 'examples', '黄金样例_E01S02', '包.md')


def run(argv):
    p = subprocess.run([P, AP] + argv, capture_output=True, text=True, encoding='utf-8')
    return p.returncode, (p.stdout or '') + (p.stderr or '')


def result_line(out):
    lines = [l for l in out.splitlines() if l.startswith('结果：')]
    return lines[-1] if lines else ''


rows = []


def case(name, ok, detail=''):
    rows.append((name, ok, detail))


# X1 不存在的文件：读不到 ≠ 没查完
rc, out = run([os.path.join(ROOT, 'examples', '__不存在的包__.md'), '--no-log'])
case('X1 不存在的文件 → rc=2', rc == 2 and '未查' not in result_line(out), 'rc=%d ｜ %s' % (rc, out.strip().splitlines()[-1:] or ''))

# X2 空参数：用法错误
rc, out = run([])
case('X2 空参数 → rc=2', rc == 2, 'rc=%d' % rc)

# X3 裸调用：包内自足度不够，一堆「未查」
rc, out = run([A2, '--no-log'])
rl = result_line(out)
m = re.search(r'/\s*(\d+)\s*未查', rl)
case('X3 A2 裸调用（有未查）→ rc=4', rc == 4 and bool(m) and int(m.group(1)) > 0,
     'rc=%d ｜ %s' % (rc, rl))

# X4 --auto 全查全过
rc, out = run([A2, '--auto', '--no-log'])
rl = result_line(out)
case('X4 A2 --auto（全查全过）→ rc=0', rc == 0 and '0 error / 0 warning' in rl and '未查' not in rl,
     'rc=%d ｜ %s' % (rc, rl))

# X5 有 warning 也有未查 → 4，不是 3。这条是「未查比 warning 优先」的锁。
rc, out = run([E01, '--auto', '--no-log'])
rl = result_line(out)
m = re.search(r'/\s*(\d+)\s*warning', rl)
case('X5 E01S02（W + 未查）→ rc=4 而非 3', rc == 4 and bool(m) and int(m.group(1)) > 0,
     'rc=%d ｜ %s' % (rc, rl))

# X6 自洽：rc=0 时必须真·0E/0W；rc=4 时结果行必须真有未查。防止「码对不上报告」。
rc, out = run([A2, '--auto', '--no-log'])
rl = result_line(out)
ok6 = (rc == 0) == ('0 error / 0 warning' in rl and '未查' not in rl)
case('X6 退出码与结果行自洽（0 ⟺ 全清）', ok6, 'rc=%d ｜ %s' % (rc, rl))

print('')
print('退出码五态回归')
print('─' * 60)
fail = 0
for name, ok, detail in rows:
    if ok:
        print('  ✅ %s' % name)
    else:
        fail += 1
        print('  ❌ %s　%s' % (name, detail))
print('─' * 60)
print('结果：%d 过 / %d 败' % (len(rows) - fail, fail))
sys.exit(0 if fail == 0 else 1)
