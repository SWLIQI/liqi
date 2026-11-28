# -*- coding: utf-8 -*-
"""selftest_release.py —— 证明「发布台账 + 分片完整性」这道门会红（U22 · v7.0.0）。

八组，全部在临时沙箱里跑（绝不动真仓库）：
  T1 原样 → 必绿
  T2 台账首条版本 ≠ SKILL.md version → 必红（版本升了没记发布／记了没升版本）
  T3 发布记录缺 fixtures 字段 → 必红（四要件不许空着）
  T4 台账日期与 CHANGELOG 节标题日期不符 → 必红
  T5 主文件超 120KB 预算 → 必红（体量治理被回退）
  T6 索引列了不存在的归档文件 → 必红（改名/删档后索引没跟）
  T7 同一版本同时出现在主文件与归档 → 必红（拆片重复写入）
  T8 归档文件名区间与内部真实区间不符 → 必红（标签说谎）

末行口径：必须是「%d 通过 / %d 败」，否则 run_all_checks 认不出结果。
"""
from __future__ import print_function

import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CHECKER = os.path.join(HERE, 'check_release.py')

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


def write(p, s):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)


def make_sandbox(tmp):
    os.makedirs(os.path.join(tmp, 'scripts'))
    shutil.copy2(os.path.join(ROOT, 'CHANGELOG.md'), os.path.join(tmp, 'CHANGELOG.md'))
    shutil.copy2(os.path.join(ROOT, 'SKILL.md'), os.path.join(tmp, 'SKILL.md'))
    shutil.copytree(os.path.join(ROOT, 'docs', 'changelog'), os.path.join(tmp, 'docs', 'changelog'))
    os.makedirs(os.path.join(tmp, 'release'))
    shutil.copy2(os.path.join(ROOT, 'release', 'releases.json'), os.path.join(tmp, 'release', 'releases.json'))
    return tmp


def run(sb):
    env = dict(os.environ)
    env['PYTHONUTF8'] = '1'
    env['PYTHONIOENCODING'] = 'utf-8'
    p = subprocess.run([sys.executable, CHECKER, sb], cwd=ROOT, env=env,
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    return p.returncode, (p.stdout or '') + (p.stderr or '')


def main():
    tmp = tempfile.mkdtemp(prefix='liqi_rel_')
    try:
        # T1
        sb = make_sandbox(os.path.join(tmp, 't1'))
        code, out = run(sb)
        check('T1 原样必绿', code == 0, 'exit=%d' % code)
        check('T1 报出台账与分片计数', '发布台账' in out and '归档' in out)

        # T2 台账首条版本与 SKILL 不符
        sb = make_sandbox(os.path.join(tmp, 't2'))
        lp = os.path.join(sb, 'release', 'releases.json')
        d = json.loads(read(lp))
        d['releases'][0]['version'] = '9.9.9'
        d['releases'][0]['date'] = '2026-11-25'
        write(lp, json.dumps(d, ensure_ascii=False, indent=2))
        code, out = run(sb)
        check('T2 首条版本≠SKILL 必红', code == 2 and '台账首条' in out, 'exit=%d' % code)

        # T3 缺 fixtures 字段
        sb = make_sandbox(os.path.join(tmp, 't3'))
        lp = os.path.join(sb, 'release', 'releases.json')
        d = json.loads(read(lp))
        d['releases'][0]['fixtures'] = ''
        write(lp, json.dumps(d, ensure_ascii=False, indent=2))
        code, out = run(sb)
        check('T3 四要件空着必红', code == 2 and 'fixtures' in out, 'exit=%d' % code)

        # T4 日期不符
        sb = make_sandbox(os.path.join(tmp, 't4'))
        lp = os.path.join(sb, 'release', 'releases.json')
        d = json.loads(read(lp))
        # 注入值必须与真实日期不同，否则「改坏」等于没改（v7.0.1 踩过：硬写 2026-11-26
        # 恰好就是首条的真实发布日，注入无效、自测空转成绿）。
        # 做法：把首条日期往后挪一年，仍保证 ISO 形状合法，只在「与日志不符」这一点上出错。
        d0 = d['releases'][0]['date']
        d['releases'][0]['date'] = '%d%s' % (int(d0[:4]) + 1, d0[4:])
        write(lp, json.dumps(d, ensure_ascii=False, indent=2))
        code, out = run(sb)
        check('T4 日期与日志不符必红', code == 2 and '日期' in out, 'exit=%d' % code)

        # T5 主文件超预算
        sb = make_sandbox(os.path.join(tmp, 't5'))
        mp = os.path.join(sb, 'CHANGELOG.md')
        write(mp, read(mp) + ('\n填充行，用来把主文件顶过 120KB 预算。\n' * 2000))
        code, out = run(sb)
        check('T5 主文件超预算必红', code == 2 and '超预算' in out, 'exit=%d' % code)

        # T6 索引列了不存在的归档
        sb = make_sandbox(os.path.join(tmp, 't6'))
        mp = os.path.join(sb, 'CHANGELOG.md')
        ghost = '| [`docs/changelog/v9.0.0~v9.9.0.md`](docs/changelog/v9.0.0~v9.9.0.md) | v9.0.0 ~ v9.9.0 | 3 | 1 |'
        write(mp, read(mp).replace('## 归档索引', '## 归档索引\n\n' + ghost, 1))
        code, out = run(sb)
        check('T6 索引指向不存在的文件必红', code == 2 and '不存在' in out, 'exit=%d' % code)

        # T7 版本重复：把主文件某一节追加到最老归档片
        sb = make_sandbox(os.path.join(tmp, 't7'))
        mp = os.path.join(sb, 'CHANGELOG.md')
        mt = read(mp)
        m = re.search(r'^## (6\.23\.0).*?(?=^## |\Z)', mt, re.M | re.S)
        sec = m.group(0).rstrip('\n')
        arc = os.path.join(sb, 'docs', 'changelog', 'v3.0.0~v4.7.7.md')
        write(arc, read(arc) + '\n\n' + sec + '\n')
        code, out = run(sb)
        check('T7 版本重复必红', code == 2 and '重复' in out, 'exit=%d' % code)

        # T8 归档文件名与内部区间不符
        sb = make_sandbox(os.path.join(tmp, 't8'))
        arc = os.path.join(sb, 'docs', 'changelog', 'v5.3.0~v5.6.6.md')
        os.replace(arc, os.path.join(sb, 'docs', 'changelog', 'v5.0.0~v5.6.6.md'))
        code, out = run(sb)
        check('T8 文件名区间说谎必红', code == 2 and ('区间' in out or '不符' in out), 'exit=%d' % code)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print('\n%d 通过 / %d 败' % (PASS, FAIL))
    sys.exit(0 if FAIL == 0 else 2)


if __name__ == '__main__':
    main()
