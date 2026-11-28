# -*- coding: utf-8 -*-
"""selftest_matrix.py —— 证明三模型面矩阵门会红（G4 · v7.0.0）。

矩阵最怕的不是算错，是**它变成一张手写的表**：数字是上一次的、面是猜的、空格当默认。
所以七组全部打在「记录 vs 实测」的偏差上，用临时 matrix.json 注入，不动 release/matrix.json：

  T1 原记录必绿
  T2 check_prompt error 数被篡改 → 必红（记录过期 / 编数字）
  T3 某格 n/a 没写理由 → 必红（不适用不是免检）
  T4 某例的面被改写 → 必红（面漂移，判据适用性跟着错）
  T5 无样例面的 evidence 被删 → 必红（降级必须留覆盖来源）
  T6 缺「错面误红」反证 → 必红（没有它分不清门不属于这个面 vs 包挂了）
  T7 记录漏了样例 → 必红
  T8 有 🔴 级别的风险格 → 必红（真阻断不许被 warn 掩掉）

末行口径：必须是「%d 通过 / %d 败」。
"""
from __future__ import print_function

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
GATE = os.path.join(HERE, 'matrix_gate.py')
SRC = os.path.join(ROOT, 'release', 'matrix.json')

PASS = 0
FAIL = 0


def check(name, cond, detail=''):
    global PASS, FAIL
    if cond:
        PASS += 1
        print('  ✅ %s' % name)
    else:
        FAIL += 1
        print('  ❌ %s%s' % (name, ('—— ' + detail) if detail else ''))


def load(p):
    with io.open(p, 'r', encoding='utf-8') as f:
        return json.loads(f.read())


def dump(p, d):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps(d, ensure_ascii=False, indent=2))


def run(mp):
    env = dict(os.environ)
    env['PYTHONUTF8'] = '1'
    env['PYTHONIOENCODING'] = 'utf-8'
    p = subprocess.run([sys.executable, GATE, '--verify', '--matrix', mp], cwd=ROOT, env=env,
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    return p.returncode, (p.stdout or '') + (p.stderr or '')


def main():
    tmp = tempfile.mkdtemp(prefix='liqi_mx_')
    w = lambda n: os.path.join(tmp, n)
    try:
        code, out = run(SRC)
        check('T1 原记录必绿', code == 0, 'exit=%d' % code)

        d = load(SRC)
        d['cells'][0]['gates']['check_prompt']['error'] = 9
        dump(w('t2.json'), d)
        code, out = run(w('t2.json'))
        check('T2 篡改 error 数必红', code == 2 and '没重录' in out, 'exit=%d' % code)

        d = load(SRC)
        d['cells'][0]['gates']['check_prompt_h3'] = {'verdict': 'n/a', 'reason': ''}
        dump(w('t3.json'), d)
        code, out = run(w('t3.json'))
        check('T3 不适用无理由必红', code == 2 and '不适用不是免检' in out, 'exit=%d' % code)

        d = load(SRC)
        d['cells'][0]['face'] = 'H3' if d['cells'][0]['face'] != 'H3' else '2.0'
        dump(w('t4.json'), d)
        code, out = run(w('t4.json'))
        check('T4 面被改写必红', code == 2 and '面漂移' in out, 'exit=%d' % code)

        d = load(SRC)
        # v7.0.1：H3 有了正式样例后，仓库里可能一个 no-sample 面都没有了。
        # 这时 T5 不能跟着消失（「无样例面的降级义务」这条判据还在），改成**在临时记录里造一个**：
        # 把某个面改写成 no-sample 并删掉 evidence，门必须仍然报「没写覆盖来源」。
        face_key = sorted((d.get('faces') or {}).keys())[0]
        d['faces'][face_key] = {
            'packs': [],
            'status': 'no-sample',
            'reason': '造出来的无样例面（自测用）',
            'fallback': '用 selftest 覆盖',
            'recorded': True,
        }
        dump(w('t5.json'), d)
        code, out = run(w('t5.json'))
        check('T5 无样例面缺覆盖来源必红', code == 2 and '覆盖来源' in out, 'exit=%d' % code)

        d = load(SRC)
        d.pop('wrong_face_probe', None)
        dump(w('t6.json'), d)
        code, out = run(w('t6.json'))
        check('T6 缺错面误红反证必红', code == 2 and '反证' in out, 'exit=%d' % code)

        d = load(SRC)
        d['cells'] = d['cells'][:-1]
        dump(w('t7.json'), d)
        code, out = run(w('t7.json'))
        check('T7 漏样例必红', code == 2 and '漏了样例' in out, 'exit=%d' % code)

        d = load(SRC)
        if d['cells'][0]['gates']['audit_risk'].get('risk') is None:
            d['cells'][0]['gates']['audit_risk'] = {'verdict': 'warn', 'risk': 4}
        d['cells'][0]['gates']['audit_risk']['risk'] = 99
        dump(w('t8.json'), d)
        code, out = run(w('t8.json'))
        check('T8 风险分被篡改必红', code == 2 and 'audit_risk' in out, 'exit=%d' % code)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print('\n%d 通过 / %d 败' % (PASS, FAIL))
    sys.exit(0 if FAIL == 0 else 2)


if __name__ == '__main__':
    main()
