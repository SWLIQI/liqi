# -*- coding: utf-8 -*-
"""selftest_rule_table.py —— 证明「规则总表门」会红，也会绿（U15）。

五组：
  T1 干净仓库 → 必绿（表由生成器写、脚本与表一致）
  T2 脚本里新加一个码、表没重生 → 必红且点名该码
  T3 表里留一个脚本里没有的码 → 必红且点名该码
  T4 表文件缺失 → 必红且点名缺失路径
  T5 人工补的「说明」在重生成后仍然保留（不被生成器冲掉）

末行口径：必须是「%d 通过 / %d 败」，否则 run_all_checks 认不出结果。
"""
from __future__ import print_function

import io
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_rule_table as B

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


def make_repo(tmp):
    os.makedirs(os.path.join(tmp, 'scripts'))
    os.makedirs(os.path.join(tmp, 'references'))
    io.open(os.path.join(tmp, 'scripts', 'check_prompt.mjs'), 'w', encoding='utf-8').write(
        "const c1 = 'E-BEAT-001';\nconst c2 = 'W-PARAM-RATIO';\n")
    io.open(os.path.join(tmp, 'scripts', 'audit_project.py'), 'w', encoding='utf-8').write(
        "sections = []\nsections.append(('C2. 场景时段漂移',) + f())\n")
    io.open(os.path.join(tmp, 'scripts', 'audit_contract.py'), 'w', encoding='utf-8').write(
        "# CT1 阶段产物完整性\ncode = 'CT1'\n")
    io.open(os.path.join(tmp, 'scripts', 'scan_conflicts.py'), 'w', encoding='utf-8').write(
        '"""\n  K1 代码块围栏奇数      —— 没闭合\n"""\n')
    B.main(tmp, write=True)
    return tmp


def main():
    tmp = tempfile.mkdtemp(prefix='liqi_rule_')
    try:
        root = make_repo(tmp)

        # T1 干净
        errs, _ = B.diff(root)
        check('T1 干净仓库必绿（脚本 4 码 ↔ 表 4 码）', errs == [], str(errs))

        # T2 脚本新增码、表未重生
        p = os.path.join(root, 'scripts', 'check_prompt.mjs')
        io.open(p, 'a', encoding='utf-8').write("const c3 = 'E-NEW-RULE-999';\n")
        errs, _ = B.diff(root)
        check('T2 脚本新增码未重生表 → 红且点名', any('E-NEW-RULE-999' in e for e in errs), str(errs))

        # T3 表里多个脚本没有的码
        io.open(p, 'w', encoding='utf-8').write("const c1 = 'E-BEAT-001';\nconst c2 = 'W-PARAM-RATIO';\n")
        tp = os.path.join(root, 'references', '00_规则总表.md')
        io.open(tp, 'a', encoding='utf-8').write(
            '| `E-GHOST-RULE` | E（阻断） | check_prompt.mjs | 1 | — |\n')
        errs, _ = B.diff(root)
        check('T3 表有码脚本没有 → 红且点名', any('E-GHOST-RULE' in e for e in errs), str(errs))

        # T4 表缺失
        os.remove(tp)
        errs, _ = B.diff(root)
        check('T4 表文件缺失 → 红且点名路径', any('00_规则总表.md' in e for e in errs), str(errs))

        # T5 人工说明保留
        B.main(root, write=True)
        t = io.open(tp, encoding='utf-8').read().split('\n')
        hit = [i for i, l in enumerate(t) if '`E-BEAT-001`' in l]
        check('T5 前置：找到 E-BEAT-001 行', bool(hit), str(hit))
        cells = t[hit[0]].split('|')
        cells[5] = ' ✍ 节拍缺起止（人写的说明） '
        t[hit[0]] = '|'.join(cells)
        io.open(tp, 'w', encoding='utf-8', newline='\n').write('\n'.join(t))
        B.main(root, write=True)
        t2 = io.open(tp, encoding='utf-8').read()
        check('T5 人工说明在重生成后保留', '节拍缺起止（人写的说明）' in t2,
              'parse=%r ／ 编辑行=%r' % (B.parse_table(root).get('E-BEAT-001'), t[hit[0]]))
        errs, _ = B.diff(root)
        check('T5b 重生成后仍一致', errs == [], str(errs))

        # T6 「码 + 空格 + 文案」同一字面量也必须被收进来（v7.0.2 的真事故）
        # 事故：audit_project.py 用 errors.append('E-DECISIONS-EMPTY 决策流水解析出 0 条…')
        # 这种 idiom 写码，旧正则要求整条引号里只有码 → 41 个码从没进过总表；
        # 而表与扫描用同一正则，两边一起漏，check_rule_table 一直绿。此断言就是把那条缝焊死。
        p2 = os.path.join(root, 'scripts', 'check_prompt.mjs')
        io.open(p2, 'w', encoding='utf-8').write(
            "const c1 = 'E-BEAT-001';\n"
            "const c2 = 'W-PARAM-RATIO';\n"
            "f('E-INLINE-MSG 后面直接跟中文文案');\n"
            'g("W-INLINE-MSG2 双引号也行");\n'
            "h('E-BEAT-' + n);\n")          # 模板片段：必须以连字符结尾而被拒收
        B.main(root, write=True)
        t3 = io.open(tp, encoding='utf-8').read()
        check('T6a 码后跟文案的 idiom 被收进总表',
              '`E-INLINE-MSG`' in t3 and '`W-INLINE-MSG2`' in t3, t3[:200])
        check('T6b 以连字符结尾的模板片段不得被当成码',
              'E-BEAT-`' not in t3 and '`E-BEAT-`' not in t3, '疑似收进 E-BEAT-')
        errs, _ = B.diff(root)
        check('T6c 收进来之后表与脚本仍一致', errs == [], str(errs))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print('\n规则总表门自测：%d 通过 / %d 败' % (PASS, FAIL))
    sys.exit(1 if FAIL else 0)


if __name__ == '__main__':
    main()
