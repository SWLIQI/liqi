# -*- coding: utf-8 -*-
"""selftest_handoff.py —— 证明「三段式交接 + 缺失即降级」这道门会红（U20/U21 · v7.0.0）。

八组，全部在临时文件上跑（不改仓库里的样例）：
  T1 fixtures/handoff_ok.json → 必绿
  T2 fixtures/handoff_degraded.json → 必绿（缺席但写了降级三件套）
  T3 available=false 却没写 degraded → 必红（假称跑过）
  T4 degraded 缺 reason/fallback/recorded → 必红
  T5 diagnosis 标 available=true 但某镜 diagnosis 为空 → 必红（拿到了却没落）
  T6 shot_id 重复 → 必红（诊断会挂错镜）
  T7 surface.ratio 不在白名单 / model 不在枚举 → 必红
  T8 skeleton_from.shots 与实际镜数不符 → 必红
  T9 schema 错 / JSON 非法 → 必红

末行口径：必须是「%d 通过 / %d 败」，否则 run_all_checks 认不出结果。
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
CHECKER = os.path.join(HERE, 'check_handoff.py')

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


def read(p):
    with io.open(p, 'r', encoding='utf-8') as f:
        return f.read()


def load(p):
    return json.loads(read(p))


def dump(p, d):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps(d, ensure_ascii=False, indent=2))


def run(tgt):
    env = dict(os.environ)
    env['PYTHONUTF8'] = '1'
    env['PYTHONIOENCODING'] = 'utf-8'
    p = subprocess.run([sys.executable, CHECKER, tgt], cwd=ROOT, env=env,
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    return p.returncode, (p.stdout or '') + (p.stderr or '')


def main():
    tmp = tempfile.mkdtemp(prefix='liqi_hd_')
    okp = os.path.join(ROOT, 'fixtures', 'handoff_ok.json')
    dgp = os.path.join(ROOT, 'fixtures', 'handoff_degraded.json')
    w = lambda n: os.path.join(tmp, n)
    try:
        # T1 / T2
        code, out = run(okp)
        check('T1 合格样例必绿', code == 0, 'exit=%d' % code)
        code, out = run(dgp)
        check('T2 降级样例必绿（缺席但有降级记录）', code == 0, 'exit=%d' % code)

        # T3 available=false 无 degraded
        d = load(dgp)
        del d['handoff']['diagnosis_from']['degraded']
        dump(w('t3.json'), d)
        code, out = run(w('t3.json'))
        check('T3 缺席不写降级必红', code == 2 and '没写 degraded' in out, 'exit=%d' % code)

        # T4 degraded 缺字段
        d = load(dgp)
        d['handoff']['diagnosis_from']['degraded'] = {'reason': '未安装'}
        dump(w('t4.json'), d)
        code, out = run(w('t4.json'))
        check('T4 降级缺 fallback/recorded 必红', code == 2 and 'fallback' in out, 'exit=%d' % code)

        # T5 available=true 但镜上字段空
        d = load(okp)
        d['shots'][1]['diagnosis'] = '   '
        dump(w('t5.json'), d)
        code, out = run(w('t5.json'))
        check('T5 回填缺失必红', code == 2 and '拿到了却没落' in out, 'exit=%d' % code)

        # T6 shot_id 重复
        d = load(okp)
        d['shots'][1]['shot_id'] = d['shots'][0]['shot_id']
        dump(w('t6.json'), d)
        code, out = run(w('t6.json'))
        check('T6 镜号重复必红', code == 2 and '重复' in out, 'exit=%d' % code)

        # T7 面参数非法
        d = load(okp)
        d['surface']['ratio'] = '2:1'
        dump(w('t7.json'), d)
        code, out = run(w('t7.json'))
        check('T7 画幅不在白名单必红', code == 2 and '白名单' in out, 'exit=%d' % code)
        d = load(okp)
        d['surface']['model'] = '1.0'
        dump(w('t7b.json'), d)
        code, out = run(w('t7b.json'))
        check('T7b 模型面不在枚举必红', code == 2 and '枚举' in out, 'exit=%d' % code)

        # T8 skeleton_from.shots 与实际不符
        d = load(okp)
        d['handoff']['skeleton_from']['shots'] = 3
        dump(w('t8.json'), d)
        code, out = run(w('t8.json'))
        check('T8 镜数声明与实际不符必红', code == 2 and 'skeleton_from.shots' in out, 'exit=%d' % code)

        # T9 schema 错 / JSON 非法
        d = load(okp)
        d['schema'] = 'liqi.handoff.v0'
        dump(w('t9.json'), d)
        code, out = run(w('t9.json'))
        check('T9a schema 不符必红', code == 2 and 'schema' in out, 'exit=%d' % code)
        with io.open(w('t9b.json'), 'w', encoding='utf-8') as f:
            f.write('{ 这不是 json ')
        code, out = run(w('t9b.json'))
        check('T9b JSON 非法必红', code == 2 and '不是合法 JSON' in out, 'exit=%d' % code)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print('\n%d 通过 / %d 败' % (PASS, FAIL))
    sys.exit(0 if FAIL == 0 else 2)


if __name__ == '__main__':
    main()
