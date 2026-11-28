#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""参考库可达性检查（v6.21.0 · U15 前置）

治的病：**文件在库里，但没有一条路能从 SKILL.md 走到它**。
6.20.0 的体检脚本只管 `SKILL.md` / `README` / `scripts` 的码号与计数，
`references/` 里 113 份文档一份都没查过——于是「写了没人读」的文档可以无限堆积：

  · 有人新建 `references/风格锚_纸扎.md`，没登记进 Load Map、也没挂进 `风格路由表.md`，
    结果它只能靠人翻目录翻到——**等于没写**；
  · 反过来 Load Map 指着 `references/XX.md` 而文件被改名 / 删掉，
    点进去是空的，读的人只会以为「这 skill 坏了」。

两种都不报错，因为**没人查过谁指向谁**。

做法：从 `SKILL.md` 出发做一次闭包（BFS）。沿「提到文件名」的边一路走下去，
最后要求 `references/` 里每一份 `.md` / `.json` 都被走到；并且沿路提到的
`references/xxx.md` 必须真的存在。走不到 = ERROR（孤儿文档），指空 = ERROR（断链）。

不做的事：不判内容对错、不判该不该存在。**「有没有人读得到」是可机检的，
「写得好不好」不是。** 这条门只负责前者。

用法：
  python scripts/check_refs_reachable.py            # 检查（0 = 全可达，1 = 有孤儿/断链）
  python scripts/check_refs_reachable.py --list     # 顺带列出每份文档是被谁带进来的
  python scripts/check_refs_reachable.py --json     # 机器可读输出
"""

import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# LIQI_REFS_ROOT 只为「自测」存在：让自测能在临时目录里造一个孤儿文档 / 断链，
# 证明这条门真的会红。**没有这个后门，就只能证明它在干净仓库里是绿的**——
# 而「只在干净输入上绿」的门，正是这次审计要治的病。
ROOT = os.environ.get('LIQI_REFS_ROOT') or os.path.dirname(HERE)

# 入口：模型每次都会先读的文件。只从这三个出发，多一个入口就等于多一条豁免路。
ENTRIES = ['SKILL.md', 'README.md', 'README.en.md']

# 沿路找「提到某个文件名」。只认 references/ 下的文件名，避免把正文里同名的普通词算成引用。
LINK_RE = None  # 运行时按文件清单编译

# 断链检测：references/<名> 前面紧贴 '/'、字母、数字、下划线、连字符 → 说明属于**别人**的路径
# （`sd-combat-engine/references/xxx.md`、`short-drama-director/references/yyy.md` 这类引用出处），
# 不是 liqi 自己的链接，不能算断链。
DANGLING_RE = re.compile(r'(?<![A-Za-z0-9_/\-])references/([^\s`）)、，。|]+?\.(?:jsonl|json|md))')

# 明确不算「文档」的东西（构建期产物 / 归档），必须写明为什么，不许悄悄加。
NOT_DOC = {
    'README-索引.md': None,  # 索引本身是入口表，由 SKILL.md 指向；它列全量，但不算被「业务」引用
}


def _read(p):
    try:
        with io.open(p, encoding='utf-8', errors='replace') as f:
            return f.read()
    except OSError:
        return ''


def main(argv):
    verbose = '--list' in argv
    as_json = '--json' in argv
    unknown = [a for a in argv if a not in ('--list', '--json')]
    if unknown:
        print('E-USAGE：不认识的参数 %s' % ' '.join(unknown))
        print('用法：python scripts/check_refs_reachable.py [--list] [--json]')
        return 2

    refs_dir = os.path.join(ROOT, 'references')
    if not os.path.isdir(refs_dir):
        print('E-INPUT：找不到 references/ —— %s' % refs_dir)
        return 2

    ref_files = sorted(f for f in os.listdir(refs_dir)
                       if f.endswith('.md') or f.endswith('.json'))
    # 文件名足够独特（都带「_」或中文全名），直接按名匹配；按长度降序避免短名先命中
    link_re = re.compile('|'.join(re.escape(f) for f in
                                  sorted(ref_files, key=len, reverse=True)))

    # ── 闭包 ────────────────────────────────────────────────────────────────
    seen = {}          # 文件名 -> 引它进来的来源
    queue = []
    missing = []       # (来源, 断链路径)
    for e in ENTRIES:
        p = os.path.join(ROOT, e)
        if os.path.isfile(p):
            queue.append((e, _read(p)))

    visited_sources = set()
    while queue:
        src, text = queue.pop(0)
        if src in visited_sources:
            continue
        visited_sources.add(src)
        # 断链：文中出现 references/xxx.md 形式但文件不存在。
        # 两个必须排除的假阳性（第一版 26 条「断链」里绝大多数都是这两类）：
        #  ① 别的 skill 的路径——`sd-combat-engine/references/combat-iron-laws.md` 是引用出处，
        #    不是 liqi 自己的文件。判据：references 前面紧贴 '/' 或字母 = 属于别人的路径。
        #  ② 占位符——`references/风格锚_<slug>.md`、`references/*.md` 是写法示意，不是链接。
        for m in DANGLING_RE.finditer(text):
            name = m.group(1)
            if any(c in name for c in '<>*?$'):
                continue
            if name not in ref_files and not os.path.exists(os.path.join(ROOT, 'references', name)):
                missing.append((src, 'references/' + name))
        for name in link_re.findall(text):
            if name == src or name in seen:
                continue
            seen[name] = src
            p = os.path.join(refs_dir, name)
            if os.path.isfile(p):
                queue.append((name, _read(p)))

    orphan = [f for f in ref_files if f not in seen and f not in NOT_DOC]
    orphans_explained = [f for f in ref_files if f in NOT_DOC]

    # ── 输出 ────────────────────────────────────────────────────────────────
    if as_json:
        print(json.dumps({
            'total': len(ref_files), 'reachable': len(seen),
            'orphan': orphan, 'missing': [{'from': a, 'to': b} for a, b in missing],
            'exempt': orphans_explained,
            'edges': seen,
        }, ensure_ascii=False, indent=1))
    else:
        print('参考库可达性：%d 份文档，可达 %d 份' % (len(ref_files), len(seen)))
        if verbose:
            for f in ref_files:
                if f in seen:
                    print('  ✅ %-34s ← %s' % (f, seen[f]))
        for f in orphans_explained:
            print('  ○ %s（豁免：构建期/归档文档，不是业务引用目标）' % f)
        if missing:
            print('\n断链 %d 条（文件指着不存在的路径，点进去是空的）：' % len(missing))
            for a, b in missing[:40]:
                print('  ❌ %s → %s' % (a, b))
        if orphan:
            print('\n孤儿文档 %d 份（从 SKILL.md 沿引用走不到，等于不会有人读）：' % len(orphan))
            for f in orphan:
                print('  ❌ %s' % f)
            print('  修法：① 挂进 SKILL.md 的 Load Map（它是主路由）；或 ② 从某份已可达的文档里引用它；'
                  '\n        ③ 如果它就是历史留档，加进本脚本 NOT_DOC 并写明理由。**不许留着不管。**')

    n_bad = len(orphan) + len(missing)
    if as_json:
        pass
    else:
        print('\n合计：%d ERROR / 0 WARN —— %s'
              % (n_bad, '有 ERROR，先补引用再交付' if n_bad else '全可达'))
    return 1 if n_bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
