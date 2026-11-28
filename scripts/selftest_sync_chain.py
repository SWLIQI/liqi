#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""同步链自测（v7.1.0 · 批次 1）

这四个脚本会**写别人的磁盘**：同步器漏目录 → 副本静默缺文件（v6.20.1 / v6.25.0 各栽一次）；
头部保留式同步写错 → 副本 SKILL.md 的 name/version/横幅被抹掉（v5.44.0 栽过）；
安装器 prune 误删 → 镜像少文件。它们唯一的把关是跑完看 check_copies，
但同步器本身改坏时，check_copies 已经把坏的当基准。

本自测**只在临时目录里造仓库**，绝不碰真实副本。每组断言都对应一次真实事故或一条明确口径。

用法：python scripts/selftest_sync_chain.py
退出码：0 全过；1 有败
"""
from __future__ import print_function

import io
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import sync_copies as SC        # noqa: E402
import sync_copy_skill as SS    # noqa: E402
import sync_copy_changelog as SL  # noqa: E402
import deploy_install as DI     # noqa: E402
import check_copies as CC       # noqa: E402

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


def w(p, s):
    d = os.path.dirname(p)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    io.open(p, 'w', encoding='utf-8', newline='\n').write(s)


def r(p):
    return io.open(p, encoding='utf-8').read()


def build_main(tmp):
    """造一个最小主库：每类目录各放一个文件，examples 根下也放一个（v6.20.1 的盲区）。"""
    main = os.path.join(tmp, 'main')
    w(os.path.join(main, 'scripts', 'tool.py'), '# tool\n')
    w(os.path.join(main, 'scripts', 'notcopy.pyc'), 'x')
    w(os.path.join(main, 'references', 'ref1.md'), 'ref1\n')
    w(os.path.join(main, 'references', 'ref1.json'), '{}\n')
    w(os.path.join(main, 'examples', 'E1', '包.md'), 'pack\n')
    w(os.path.join(main, 'examples', 'expected.json'), '{"a": 1}\n')       # 根下文件
    w(os.path.join(main, 'fixtures', 'bad', '01.md'), 'bad\n')            # 递归
    w(os.path.join(main, 'docs', 'changelog', 'v1~v2.md'), '# arc\n')     # 递归
    w(os.path.join(main, 'release', 'releases.json'), '{"releases": []}\n')
    w(os.path.join(main, 'CHANGELOG.md'), '# chg\n')
    w(os.path.join(main, 'README.md'), '# readme\n')
    w(os.path.join(main, 'SKILL.md'), '---\nname: liqi-video-forge\nversion: "7.1.0"\n---\n'
                                      '# liqi\n\n## 一\n主库正文标记 MAIN_BODY\n')
    return main


def build_copy(tmp, main):
    """造一个最小副本：另带团队自有 references 与自有版本。"""
    copy = os.path.join(tmp, 'copy')
    for sub in ('scripts', 'references', 'examples', 'fixtures', 'docs', 'release'):
        os.makedirs(os.path.join(copy, sub))
    team = sorted(SC.TEAM_REFS)[0]
    w(os.path.join(copy, 'references', team), '团队自有内容，绝不能被主库覆盖\n')
    w(os.path.join(copy, 'SKILL.md'),
      '---\nname: liqi专家团\nversion: "7.4.0"\n---\n'
      '# liqi 专家团\n\n> 本目录是主库的多 agent 独立安装形态（BANNER_LINE）\n\n'
      '## 团队自有章节\n旧正文 OLD_BODY\n')
    w(os.path.join(copy, 'CHANGELOG.md'),
      '# 日志\n\n## 7.4.0 — 2026-11-20（团队自有版本线）\nOWN_ENTRY\n\n## 6.0.0 — 2026-01-01（旧）\nOLD_ENTRY\n')
    return copy, team


def main():
    global PASS, FAIL
    tmp = tempfile.mkdtemp(prefix='liqi_sync_')
    keep = False
    try:
        main_root = build_main(tmp)
        copy_root, team_ref = build_copy(tmp, main_root)

        # 把两个模块的 ROOT/HERE 指到沙箱（这是本自测唯一的“作弊”，也只改内存常量）
        SC.ROOT = main_root
        SC.HERE = os.path.join(main_root, 'scripts')

        # ── T1 同步覆盖面 ────────────────────────────
        n = SC.sync_one(copy_root, is_expert=True, note='selftest')
        expect = [
            'scripts/tool.py', 'references/ref1.md', 'references/ref1.json',
            'examples/E1/包.md', 'examples/expected.json',
            'fixtures/bad/01.md', 'docs/changelog/v1~v2.md', 'release/releases.json',
            'CHANGELOG.md', 'README.md',
        ]
        missing = [e for e in expect if not os.path.exists(os.path.join(copy_root, e))]
        check('T1 十类目标文件全部落到副本（含 examples 根下文件、fixtures/docs/release 递归）',
              not missing, '缺：%s' % missing)
        check('T1b .pyc 不进副本（同步器不搬运字节码）',
              not os.path.exists(os.path.join(copy_root, 'scripts', 'notcopy.pyc')))
        check('T1c 内容逐字节一致（examples 根下文件，v6.20.1 盲区）',
              r(os.path.join(copy_root, 'examples', 'expected.json')) == '{"a": 1}\n')

        # ── T2 团队自有 references 不被覆盖 ─────────────
        check('T2 is_expert 跳过团队自有 references（%s 保持原样）' % team_ref,
              '团队自有内容' in r(os.path.join(copy_root, 'references', team_ref)))

        # ── T3 头部保留式 SKILL 同步 ───────────────────
        code = subprocess.call([sys.executable, os.path.join(HERE, 'sync_copy_skill.py'),
                                os.path.join(main_root, 'SKILL.md'), os.path.join(copy_root, 'SKILL.md')],
                               stdout=subprocess.DEVNULL)
        s = r(os.path.join(copy_root, 'SKILL.md'))
        check('T3a 副本 name 保留（liqi专家团 ≠ 主库名）', 'name: liqi专家团' in s, s.split('\n')[:5])
        check('T3b 副本自有 version 保留（不跟随主库 7.1.0）', 'version: "7.4.0"' in s)
        check('T3c 横幅插回标题之后（榜样行还在）', 'BANNER_LINE' in s)
        check('T3d 正文换成主库（旧正文 OLD_BODY 已被替换）',
              'MAIN_BODY' in s and 'OLD_BODY' not in s)

        # ── T4 同步器不得抹掉副本自有版本线（v7.1.0 修的真事故）─────
        s = r(os.path.join(copy_root, 'CHANGELOG.md'))
        first = s.split('## ', 1)[1].strip().split('\n')[0] if '## ' in s else ''
        check('T4a 盲同步之后，自有 7.4.0 条目仍在且在最前', first.startswith('7.4.0'), '首条=%r' % first)
        check('T4b 主库条目也进来了（# chg 仍在）', 'chg' in s)
        check('T4c 自有条目只出现一次（合并不重复）', s.count('OWN_ENTRY') == 1)
        # 幂等：同一个动作再跑一遍，不应长出第二条
        SC.sync_one(copy_root, is_expert=True, note='selftest-2')
        s2 = r(os.path.join(copy_root, 'CHANGELOG.md'))
        check('T4d 再同步一次仍只有一条自有条目（幂等）', s2.count('OWN_ENTRY') == 1)

        # ── T5 安装器：干跑不落盘 / 真跑补齐 / prune 只删多出 ──
        mirror = os.path.join(tmp, 'mirror')
        os.makedirs(os.path.join(mirror, 'scripts'))
        w(os.path.join(mirror, 'scripts', 'stale.py'), '# stale\n')
        w(os.path.join(mirror, 'scripts', 'tool.py'), '# 旧内容\n')
        DI.ROOT = main_root
        DI.deploy_one(mirror, dry_run=True, prune=False)
        check('T5a --dry-run 一个文件都没动',
              r(os.path.join(mirror, 'scripts', 'tool.py')) == '# 旧内容\n'
              and not os.path.exists(os.path.join(mirror, 'references', 'ref1.md')))
        DI.deploy_one(mirror, dry_run=False, prune=True)
        check('T5b 真跑后内容变更被覆盖', r(os.path.join(mirror, 'scripts', 'tool.py')) == '# tool\n')
        check('T5c prune 删掉镜像多出的旧脚本', not os.path.exists(os.path.join(mirror, 'scripts', 'stale.py')))
        CC.ROOT = main_root
        check('T5d 部署后自证通过（verify 逐文件哈希）', DI.verify(mirror))

        # ── T6 反例：输入不可用时必须红且不许半写 ─────────
        bad = os.path.join(tmp, 'bad.md')
        w(bad, '没有 front matter 的正文\n')
        before = r(os.path.join(copy_root, 'SKILL.md'))
        code = subprocess.call([sys.executable, os.path.join(HERE, 'sync_copy_skill.py'),
                                bad, os.path.join(copy_root, 'SKILL.md')],
                               stdout=subprocess.DEVNULL)
        check('T6a 缺 front matter → 退出码 2（不是 0 也不是写一半）', code == 2, 'exit=%d' % code)
        check('T6b 失败时副本一字未改', r(os.path.join(copy_root, 'SKILL.md')) == before)

        # ── T7 反例：路径不存在必须红 ─────────────────
        code = subprocess.call([sys.executable, os.path.join(HERE, 'sync_copy_changelog.py'),
                                os.path.join(tmp, 'nope.md'), os.path.join(copy_root, 'CHANGELOG.md'), '7.4.0'],
                               stdout=subprocess.DEVNULL)
        check('T7 主库 CHANGELOG 不存在 → 退出码 2', code == 2, 'exit=%d' % code)
    except Exception as e:  # 自测自己崩了也要说清楚，而不是静默 0
        keep = True
        FAIL += 1
        print('  ❌ 自测异常：%s（现场保留：%s）' % (e, tmp))
    finally:
        if not keep:
            shutil.rmtree(tmp, ignore_errors=True)

    print('\n同步链自测：%d 通过 / %d 败' % (PASS, FAIL))
    return 1 if FAIL else 0


if __name__ == '__main__':
    sys.exit(main())
