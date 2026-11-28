# -*- coding: utf-8 -*-
"""selftest_fixtures.py —— 证明「G3 fixtures 断言门」会红，也会绿（U13/U14 收口）。

六组（每组都在临时沙箱里跑一次 check_fixtures.py，绝不动真仓库）：
  T1 原样清单 → 必绿
  T2 正例期望改成「必须退出码 1」 → 必红且点名正例（好包被打成坏）
  T3 反例期望码改成不存在的码 → 必红且点名该码（红在别的码上不算通过）
  T4 反例文件被替换成合规内容（坏包不再红） → 必红（「坏包必红」被证伪）
  T5 反例漏写 must_contain → 必红（红了但没点名，不算通过）
  T6 清单缺失 / T7 schema 不符 → 必红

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
CHECKER = os.path.join(HERE, 'check_fixtures.py')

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


def make_sandbox(tmp):
    """沙箱要能真跑门：scripts/ 与 references/ 一并拷（check_prompt 会读风格注册表等参考件），
    fixtures/ 拷实体。不拷 examples/，省时间也不影响本门。"""
    for d in ('scripts', 'references'):
        shutil.copytree(os.path.join(ROOT, d), os.path.join(tmp, d))
    shutil.copytree(os.path.join(ROOT, 'fixtures'), os.path.join(tmp, 'fixtures'))
    return tmp


def load_manifest(sandbox):
    with io.open(os.path.join(sandbox, 'fixtures', 'manifest.json'), 'r', encoding='utf-8') as f:
        return json.load(f)


def save_manifest(sandbox, data):
    with io.open(os.path.join(sandbox, 'fixtures', 'manifest.json'), 'w', encoding='utf-8') as f:
        f.write(json.dumps(data, ensure_ascii=False, indent=2))


def run_checker(sandbox):
    env = dict(os.environ)
    env['PYTHONUTF8'] = '1'
    env['PYTHONIOENCODING'] = 'utf-8'
    p = subprocess.run([sys.executable, CHECKER, sandbox], cwd=ROOT, env=env,
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    return p.returncode, (p.stdout or '') + (p.stderr or '')


def main():
    tmp = tempfile.mkdtemp(prefix='liqi_fix_')
    try:
        # T1 原样必绿
        sb = make_sandbox(os.path.join(tmp, 't1'))
        code, out = run_checker(sb)
        check('T1 原样清单必绿（exit 0）', code == 0, 'exit=%d' % code)
        check('T1 报出用例与断言计数', '用例 6 条' in out and '断言 10 次' in out, out.strip().splitlines()[:2])

        # T2 把正例期望改成必红 → 好包被打成坏必须被抓
        sb = make_sandbox(os.path.join(tmp, 't2'))
        m = load_manifest(sb)
        m['cases'][0]['gates'][0]['expect_exit'] = [1]
        save_manifest(sb, m)
        code, out = run_checker(sb)
        check('T2 正例期望被改错必红', code == 2 and 'exited' not in out.lower(), 'exit=%d' % code)
        check('T2 红在正例那一条上', 'good_minimal.md' in out and '好包应绿' in out)

        # T3 反例期望码改成不存在的码 → 红在别的码上不算通过
        sb = make_sandbox(os.path.join(tmp, 't3'))
        m = load_manifest(sb)
        for c in m['cases']:
            if c['file'] == 'bad/01_dur_mismatch.md':
                c['gates'][0]['must_contain'] = ['E-GHOST-NOT-EXIST']
        save_manifest(sb, m)
        code, out = run_checker(sb)
        check('T3 期望码不存在必红', code == 2, 'exit=%d' % code)
        check('T3 点名缺的片段', 'E-GHOST-NOT-EXIST' in out)

        # T4 反例文件被换成合规内容 → 「坏包必红」被证伪，门必须抓
        sb = make_sandbox(os.path.join(tmp, 't4'))
        good = io.open(os.path.join(sb, 'fixtures', 'good_minimal.md'), 'r', encoding='utf-8').read()
        io.open(os.path.join(sb, 'fixtures', 'bad', '05_risk_word.md'), 'w', encoding='utf-8').write(good)
        code, out = run_checker(sb)
        check('T4 坏包变绿必被抓', code == 2, 'exit=%d' % code)
        check('T4 报的是退出码/片段不符', '退出码' in out or '没有期望片段' in out)

        # T5 反例漏写 must_contain → 红了但没点名，不算通过
        sb = make_sandbox(os.path.join(tmp, 't5'))
        m = load_manifest(sb)
        for c in m['cases']:
            if c['file'] == 'bad/05_risk_word.md':
                c['gates'][0]['must_contain'] = []
        save_manifest(sb, m)
        code, out = run_checker(sb)
        check('T5 反例没点名必红', code == 2 and 'must_contain' in out, 'exit=%d' % code)

        # T6 清单缺失
        sb = make_sandbox(os.path.join(tmp, 't6'))
        os.remove(os.path.join(sb, 'fixtures', 'manifest.json'))
        code, out = run_checker(sb)
        check('T6 清单缺失必红', code == 2 and '清单缺失' in out, 'exit=%d' % code)

        # T7 schema 不符
        sb = make_sandbox(os.path.join(tmp, 't7'))
        m = load_manifest(sb)
        m['schema'] = 'liqi.fixtures.v0'
        save_manifest(sb, m)
        code, out = run_checker(sb)
        check('T7 schema 不符必红', code == 2 and 'schema' in out, 'exit=%d' % code)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print('\n%d 通过 / %d 败' % (PASS, FAIL))
    sys.exit(0 if FAIL == 0 else 2)


if __name__ == '__main__':
    main()
