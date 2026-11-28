#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""自测：参考库可达性检查到底会不会红（v6.21.0 · U15 前置）

为什么要有这一套：`check_refs_reachable.py` 在干净仓库上跑出 0 ERROR，
只能证明**它现在是绿的**，不能证明**它将来会红**。而这次审计里最贵的教训就是
「自测全绿、门却是瞎的」——6.20.0 的 19 套自测全部通过，同时它的黄金样例过不了它自己的门。

所以这里造三个仓库：
  R1 孤儿文档       —— references/ 里放一份谁都不提的 `.md`，必须 rc=1 且把它点名
  R2 断链           —— SKILL.md 指向 `references/不存在.md`，必须 rc=1 且把断链点名
  R3 干净对照       —— 只有一份被 SKILL.md 提到的文档，必须 rc=0（防止 R1/R2 是靠「永远报错」通过的）
另加两条**假阳性防线**（第一版真实踩到的）：
  R4 别人家的路径   —— 正文写 `sd-combat-engine/references/combat-iron-laws.md`，必须 rc=0
  R5 占位符         —— 正文写 `references/风格锚_<slug>.md`，必须 rc=0

用法：python scripts/selftest_refs_reachable.py
"""

import io
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CHECK = os.path.join(HERE, 'check_refs_reachable.py')
PY = sys.executable or 'python'


def run(root):
    env = dict(os.environ)
    env['LIQI_REFS_ROOT'] = root
    env['PYTHONUTF8'] = '1'
    p = subprocess.run([PY, CHECK], capture_output=True, text=True, env=env, encoding='utf-8', errors='replace')
    return p.returncode, (p.stdout or '') + (p.stderr or '')


def make_repo(tmp, name):
    d = os.path.join(tmp, name)
    os.makedirs(os.path.join(d, 'references'), exist_ok=True)
    return d


def case_orphan(tmp):
    d = make_repo(tmp, 'r1')
    with io.open(os.path.join(d, 'SKILL.md'), 'w', encoding='utf-8') as f:
        f.write('# demo\n\n见 `references/甲.md`。\n')
    with io.open(os.path.join(d, 'references', '甲.md'), 'w', encoding='utf-8') as f:
        f.write('# 甲\n')
    with io.open(os.path.join(d, 'references', '乙.md'), 'w', encoding='utf-8') as f:
        f.write('# 乙（谁都没提过我）\n')
    rc, out = run(d)
    if rc != 1:
        return False, '孤儿文档应 rc=1，实为 %d' % rc
    if '乙.md' not in out:
        return False, '报红了但没点名是哪一份孤儿'
    return True, ''


def case_dangling(tmp):
    d = make_repo(tmp, 'r2')
    with io.open(os.path.join(d, 'SKILL.md'), 'w', encoding='utf-8') as f:
        f.write('# demo\n\n见 `references/甲.md` 与 `references/不存在.md`。\n')
    with io.open(os.path.join(d, 'references', '甲.md'), 'w', encoding='utf-8') as f:
        f.write('# 甲\n')
    rc, out = run(d)
    if rc != 1:
        return False, '断链应 rc=1，实为 %d' % rc
    if '不存在.md' not in out:
        return False, '报红了但没点名是哪条断链'
    return True, ''


def case_clean(tmp):
    d = make_repo(tmp, 'r3')
    with io.open(os.path.join(d, 'SKILL.md'), 'w', encoding='utf-8') as f:
        f.write('# demo\n\n见 `references/甲.md`。\n')
    with io.open(os.path.join(d, 'references', '甲.md'), 'w', encoding='utf-8') as f:
        f.write('# 甲\n\n再往下看 `references/乙.md`。\n')
    with io.open(os.path.join(d, 'references', '乙.md'), 'w', encoding='utf-8') as f:
        f.write('# 乙（由甲带进来）\n')
    rc, out = run(d)
    if rc != 0:
        return False, '干净仓库应 rc=0，实为 %d\n%s' % (rc, out[-300:])
    if '可达 2 份' not in out:
        return False, '没数出二跳可达（甲→乙），说明闭包没走第二层'
    return True, ''


def case_other_skill_path(tmp):
    d = make_repo(tmp, 'r4')
    with io.open(os.path.join(d, 'SKILL.md'), 'w', encoding='utf-8') as f:
        f.write('# demo\n\n见 `references/甲.md`。\n')
    with io.open(os.path.join(d, 'references', '甲.md'), 'w', encoding='utf-8') as f:
        f.write('# 甲\n\n来源：老李 `sd-combat-engine/references/combat-iron-laws.md` 铁律 19。\n')
    rc, out = run(d)
    if rc != 0:
        return False, '别人家的路径不是 liqi 的断链，不应报红；实为 %d' % rc
    return True, ''


def case_placeholder(tmp):
    d = make_repo(tmp, 'r5')
    with io.open(os.path.join(d, 'SKILL.md'), 'w', encoding='utf-8') as f:
        f.write('# demo\n\n见 `references/风格锚_<slug>.md` 与 `references/*.md`。\n')
    with io.open(os.path.join(d, 'references', '甲.md'), 'w', encoding='utf-8') as f:
        f.write('# 甲\n')
    rc, out = run(d)
    if rc != 0:
        # 甲.md 现在是孤儿，rc=1 是**对的**；这里要验的是占位符没被算成断链
        if '<slug>' in out or '*.md' in out:
            return False, '把占位符当断链报了名：%s' % out[-160:].replace('\n', ' ')
    return True, ''


def main():
    tmp = tempfile.mkdtemp(prefix='liqi_refs_')
    cases = [
        ('R1 孤儿文档必须红且点名', case_orphan),
        ('R2 断链必须红且点名', case_dangling),
        ('R3 干净仓库必须绿且能走二跳', case_clean),
        ('R4 别人家路径不算断链', case_other_skill_path),
        ('R5 占位符不算断链', case_placeholder),
    ]
    ok = 0
    fails = []
    try:
        for name, fn in cases:
            try:
                good, why = fn(tmp)
            except Exception as e:  # 自测自己崩了也是失败，不能静默跳过
                good, why = False, '用例抛异常：%s' % e
            if good:
                ok += 1
                print('  ✅ %s' % name)
            else:
                fails.append((name, why))
                print('  ❌ %s —— %s' % (name, why))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # 末行必须是「N 通过 / M 败」——run_all_checks 的判定读这一行，
    # 写成「5 / 5 通过」会被判成「末行不是 0 败」（第一次跑就撞了）。
    print('\n参考库可达性自测：%d 通过 / %d 败（%d 组）' % (ok, len(fails), len(cases)))
    if fails:
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
