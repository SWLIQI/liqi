#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""liqi 三副本同步（v6.9.1 · N 项「同步脚本化」落地）

为什么需要它：
  三副本同步此前靠一次性手工脚本（cp 清单每次现写），同一天里三次把主库 SKILL.md
  误复制进 liqi专家团（owned 文件），靠 check_copies 身份守卫兜住——**同步动作本身
  必须脚本化且 owned 文件永不进清单**，这就是本脚本。

同步内容（整目录全量，不再逐文件挑——逐文件挑是三次事故的温床）：
  scripts/ 全量（.pyc 除外）
  references/ 全量（liqi专家团 的 7 份 TEAM_REFS 为副本自有，跳过）
  examples/ 全量
  根目录：CHANGELOG.md / README.md / README.en.md
  SKILL.md：**只同步到 liqi-crew(插件)**（frontmatter version 跟随主库）；
            liqi专家团 的 SKILL.md 是自有文件（团队自版本号），只追加维护横幅。

用法：
  python scripts/sync_copies.py "横幅备注"     # 备注 写进专家团维护横幅（如「C32 批 2」）
退出码：0 同步完成；1 无副本可同步（单副本环境）；2 参数错误
同步后必跑：python scripts/check_copies.py（本脚本不做一致性断言，验证归验证）
"""
from __future__ import print_function

import glob
import io
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import check_copies as cc  # noqa: E402  复用同一份副本定位与 owned 口径
import sync_copy_changelog as SL  # noqa: E402  CHANGELOG 合并逻辑（v7.1.0）

TEAM_REFS = cc._TEAM_REFS  # 专家团自有 references（主库没有，天然不会被覆盖）

ROOT_FILES = ['CHANGELOG.md', 'README.md', 'README.en.md']


def _copy_version(root):
    """从副本 SKILL.md 的 front matter 读自有版本号（读不到返回 None，退回纯覆盖）。"""
    p = os.path.join(root, 'SKILL.md')
    if not os.path.isfile(p):
        return None
    m = re.search(r'^version:\s*"([^"]+)"', io.open(p, encoding='utf-8').read(), re.M)
    return m.group(1) if m else None


def sync_one(root, is_expert, note):
    n = 0
    for f in glob.glob(os.path.join(HERE, '*')):
        if os.path.isfile(f) and not f.endswith('.pyc'):
            shutil.copy2(f, os.path.join(root, 'scripts', os.path.basename(f)))
            n += 1
    for f in glob.glob(os.path.join(ROOT, 'references', '*.md')) + \
             glob.glob(os.path.join(ROOT, 'references', '*.json')):
        base = os.path.basename(f)
        if is_expert and base in TEAM_REFS:
            continue
        shutil.copy2(f, os.path.join(root, 'references', base))
        n += 1
    for f in ROOT_FILES:
        src = os.path.join(ROOT, f)
        dst = os.path.join(root, f)
        if not os.path.isfile(src):
            continue
        # 🔴 v7.1.0 修（同步链自测撞出来的真事故）：
        # 副本 CHANGELOG 可能带**自有版本线条目**（如专家团的 7.4.0）。此前这里盲目整体覆盖，
        # 于是「抽自有条目 → 插回最前」的 sync_copy_changelog 永远合并不到东西；
        # 而 check_copies 不比对 CHANGELOG，条目被抹掉也没人报警。
        # 现在对 expert 副本改为「以主库为底 + 把自有条目插回最前」的合并写入。
        if is_expert and f == 'CHANGELOG.md' and os.path.isfile(dst):
            ver = _copy_version(root)
            if ver:
                out, kept = SL.merge_text(io.open(src, encoding='utf-8').read(),
                                          io.open(dst, encoding='utf-8').read(), ver)
                # 没有自有条目就退回纯覆盖：合并与覆盖在这里等值，但不制造多余的行尾差异
                if kept:
                    with io.open(dst, 'w', encoding='utf-8', newline='') as fh:
                        fh.write(out)
                    print('    副本 CHANGELOG 合并保留自有版本线 v%s（%d 条）' % (ver, kept))
                    n += 1
                    continue
        shutil.copy2(src, dst)
        n += 1
    ex_root = os.path.join(ROOT, 'examples')
    if os.path.isdir(ex_root):
        for d in glob.glob(os.path.join(ex_root, '*')):
            if os.path.isdir(d):
                dst = os.path.join(root, 'examples', os.path.basename(d))
                os.makedirs(dst, exist_ok=True)
                for g in glob.glob(os.path.join(d, '*')):
                    if os.path.isfile(g):
                        shutil.copy2(g, os.path.join(dst, os.path.basename(g)))
                        n += 1
            elif os.path.isfile(d):
                # 🔴 v6.20.1 修：原实现只同步 examples/*/ 里的文件，**examples/ 根下直接放的
                # 文件一律不同步**（expected.json 就这样躺了一整个版本没进镜像，check_copies
                # 报「内容不同 1 个」，看着像副本漂移，其实是同步器的盲区）。
                dst = os.path.join(root, 'examples', os.path.basename(d))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(d, dst)
                n += 1
    # fixtures/ 全量递归（v6.25.0）：G3 正反例包是判据的一部分。此前同步器只覆盖
    # scripts/references/examples 三处，fixtures 一落地就是「主库有、副本没有」；
    # 而副本自身跑 G3 时用例静默缺失、自测照样全绿——盲区与 v6.20.1 的 examples 根下文件同一类。
    fx_root = os.path.join(ROOT, 'fixtures')
    if os.path.isdir(fx_root):
        for base, dirs, files in os.walk(fx_root):
            dirs[:] = [x for x in dirs if not x.startswith('.')]
            for fn in files:
                src = os.path.join(base, fn)
                rel = os.path.relpath(src, fx_root)
                dst = os.path.join(root, 'fixtures', rel)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(src, dst)
                n += 1
    # docs/ 与 release/ 递归（v7.0.0 · U22/G4）：CHANGELOG 拆片后，docs/changelog/ 成了主文件的
    # 一半；release/releases.json 与 matrix.json 是「发布留痕」的机器事实源。这两处不同步，
    # 副本与安装镜像这边就是「日志索引指向不存在的分片、台账读不到」——而各自的自测照样全绿，
    # 因为副本里的 check_release 只看自己那份。与 fixtures 那次盲区同一类，一起堵掉。
    for sub in ('docs', 'release'):
        base_root = os.path.join(ROOT, sub)
        if not os.path.isdir(base_root):
            continue
        for base, dirs, files in os.walk(base_root):
            dirs[:] = [x for x in dirs if not x.startswith('.')]
            for f in files:
                if f.startswith('.'):
                    continue
                src = os.path.join(base, f)
                rel = os.path.relpath(src, base_root)
                dst = os.path.join(root, sub, rel)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(src, dst)
                n += 1
    skill = os.path.join(root, 'SKILL.md')
    if is_expert:
        # 🔴 owned 文件：永不复制主库 SKILL.md（v6.6.1/v6.7.0/v6.9.1 三次事故铁律）
        t = io.open(skill, encoding='utf-8').read()
        marker = '同步到主库'
        main_ver = io.open(os.path.join(ROOT, 'SKILL.md'), encoding='utf-8').read()
        import re
        mv = re.search(r'^version:\s*["\']?([\d.]+)', main_ver, re.M)
        want = '同步到主库 v%s' % (mv.group(1) if mv else '?')
        if want not in t:
            with io.open(skill, 'a', encoding='utf-8', newline='') as f:
                f.write('\n> 维护横幅：%s%s\n' % (want, ('（%s）' % note) if note else ''))
            n += 1
    else:
        shutil.copy2(os.path.join(ROOT, 'SKILL.md'), skill)
        n += 1
    return n


def main(argv):
    note = ''
    args = [a for a in argv if not a.startswith('-')]
    if len(args) > 1:
        note = args[1]
    elif len(argv) > 0 and any(a in ('-h', '--help') for a in argv):
        print(__doc__)
        return 0
    if not os.path.isfile(os.path.join(ROOT, 'SKILL.md')):
        print('E-INPUT：主库路径找不到 SKILL.md —— %s' % ROOT)
        return 2
    total = 0
    synced = 0
    for name, roots in cc.CANDIDATES:
        root = roots[0]
        if not os.path.isdir(root):
            print('%s：副本不存在，跳过' % name)
            continue
        n = sync_one(root, name == 'liqi专家团', note)
        print('%s：%d 个文件 -> %s' % (name, n, root))
        total += n
        synced += 1
    if synced == 0:
        print('单副本环境：无可同步副本（不是错误）')
        return 1
    # 安装镜像（v6.20.1 · U07 同批）：`check_copies.py` 会逐文件比对 WorkBuddy **真正加载**
    # 的那一份（`.workbuddy/skills/liqi-video-forge`），但本脚本此前只覆盖两个「副本」。
    # 实测后果：主库改完 6 个文件，镜像仍旧全旧——**改了主库不刷镜像，等于修复没上线**，
    # 而 check_copies 会一路报红，报的却不是本次改动的错。镜像按「主库全量」同步（含 SKILL.md）。
    for mirror in cc.find_install_mirrors():
        if not os.path.isdir(mirror):
            continue
        if os.path.abspath(mirror) == os.path.abspath(ROOT):
            continue
        n = sync_one(mirror, False, note)
        print('安装镜像：%d 个文件 -> %s' % (n, mirror))
        total += n
        synced += 1
    print('同步完成：%d 个文件；必跑 python scripts/check_copies.py 验证（同步 ≠ 验证）' % total)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
