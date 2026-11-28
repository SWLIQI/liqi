# -*- coding: utf-8 -*-
"""check_release.py —— 发布台账与变更日志分片的机检（U22 · v7.0.0）。

两件事一起管，因为它们失败的样子一样：都是「人以为记了，其实没记/记错了」。

一、发布四要件（`release/releases.json`，schema=liqi.release.v1）
  · 版本号：台账每条的 version 必须在 CHANGELOG（主文件或某个归档片）里有同名版本节，
            节标题里的日期必须与台账 date 一致；台账首条必须等于 SKILL.md 的 version
            —— 两者不等说明「版本升了但没记发布，或者记了但没升版本」。
  · 基线 / 夹具 / 矩阵：三个字段必填非空。空着就是没跑过，不是「没问题」。

二、CHANGELOG 分片完整性（U22 把 690KB 单文件按体量拆成 1 主 + 9 片）
  · 主文件与每个归档片 ≤ 120KB（bytes，不是字符——中文 1 字符≈3 bytes，用字符会少算一半）；
  · 索引里列的每个文件都真实存在；归档片文件名必须与它内部真实版本区间一致（防止改名后标签说谎）；
  · 主文件 + 所有归档片里的版本号合计无重复、且与索引声明的版本数之和一致（不重不漏）。

退出码：0 = 全部符合；2 = 有 ERROR（与全库其它门同口径）。
"""
from __future__ import print_function

import io
import json
import os
import re
import sys

LEDGER = os.path.join('release', 'releases.json')
SCHEMA = 'liqi.release.v1'
MAX_BYTES = 120 * 1024
VRE = re.compile(r'^## (\d+\.\d+\.\d+)\s*—\s*(\d{4}-\d{2}-\d{2})', re.M)


def resolve_root(p):
    p = os.path.abspath(p)
    return os.path.dirname(p) if os.path.basename(p).lower() == 'scripts' else p


def read(p):
    with io.open(p, 'r', encoding='utf-8') as f:
        return f.read()


def vkey(v):
    return tuple(int(x) for x in v.split('.'))


def collect(root):
    """返回 (主文件版本表, [(归档名, 版本区间lo, 版本区间hi, 版本数, bytes)], 索引行)"""
    main_p = os.path.join(root, 'CHANGELOG.md')
    main_txt = read(main_p)
    main_vs = VRE.findall(main_txt)
    idx_rows = [l for l in main_txt.split('\n') if l.startswith('| [`docs/changelog/')]
    arcs = []
    arc_dir = os.path.join(root, 'docs', 'changelog')
    if os.path.isdir(arc_dir):
        for n in sorted(os.listdir(arc_dir)):
            if not n.endswith('.md'):
                continue
            t = read(os.path.join(arc_dir, n))
            vs = re.findall(r'^## (\d+\.\d+\.\d+)', t, re.M)
            if not vs:
                continue
            arcs.append((n, min(vs, key=vkey), max(vs, key=vkey), len(vs),
                         len(t.encode('utf-8'))))
    return main_txt, main_vs, arcs, idx_rows


def main():
    root = resolve_root(sys.argv[1] if len(sys.argv) > 1 else '.')
    if not os.path.isdir(os.path.join(root, 'scripts')):
        print('❌ 根目录里没有 scripts/：%s' % root)
        print('\n合计：1 ERROR / 0 WARN —— 路径不对，这门等于没跑')
        sys.exit(2)

    errs, warns = [], []

    # ── 二、CHANGELOG 分片完整性（先跑，后面查版本节要用它的结果）
    main_txt, main_vs, arcs, idx_rows = collect(root)
    main_bytes = len(main_txt.encode('utf-8'))
    if main_bytes > MAX_BYTES:
        errs.append('CHANGELOG.md %d bytes 超预算 %d —— 体量治理被回退（拆片是为了让人和工具读得动）'
                    % (main_bytes, MAX_BYTES))
    if not arcs and main_bytes > MAX_BYTES:
        errs.append('没有归档片，而主文件已超预算 —— 需要按体积重新分片')

    idx_names = set()
    for row in idx_rows:
        m = re.search(r'`docs/changelog/([^`]+)`', row)
        if m:
            idx_names.add(m.group(1))
    arc_names = set(a[0] for a in arcs)
    for n in sorted(idx_names - arc_names):
        errs.append('索引里列了 docs/changelog/%s，但文件不存在（改名/删档后索引没跟）' % n)
    for n in sorted(arc_names - idx_names):
        errs.append('docs/changelog/%s 存在但索引没登记 —— 孤儿归档，按版本查不到' % n)

    declared = {}
    for row in idx_rows:
        m = re.search(r'\| v(\d+\.\d+\.\d+) ~ v(\d+\.\d+\.\d+) \| (\d+) \|', row)
        if not m:
            if idx_names:
                warns.append('索引行格式不标准（版本区间/版本数读不出）：%s' % row[:60])
            continue
        declared[re.search(r'`docs/changelog/([^`]+)`', row).group(1)] = (m.group(1), m.group(2), int(m.group(3)))

    for name, lo, hi, n, size in arcs:
        if size > MAX_BYTES:
            errs.append('docs/changelog/%s %d bytes 超预算 %d' % (name, size, MAX_BYTES))
        stem = name[:-3] if name.endswith('.md') else name
        m = re.match(r'v(\d+\.\d+\.\d+)~v(\d+\.\d+\.\d+)$', stem)
        if not m:
            errs.append('归档文件名 %s 不是「v旧~v新」格式，按版本号查不到' % name)
        else:
            if m.group(1) != lo or m.group(2) != hi:
                errs.append('归档 %s 的文件名区间 v%s~v%s 与内部真实区间 v%s~v%s 不符（标签说谎）'
                            % (name, m.group(1), m.group(2), lo, hi))
        d = declared.get(name)
        if d and (d[0] != lo or d[1] != hi or d[2] != n):
            errs.append('索引行与 %s 实际不符：索引声明 v%s~v%s / %d 版，实际 v%s~v%s / %d 版'
                        % (name, d[0], d[1], d[2], lo, hi, n))

    all_versions = [v for v, _ in main_vs] + [v for n, lo, hi, cnt, sz in arcs
                                              for v in re.findall(r'^## (\d+\.\d+\.\d+)',
                                                                  read(os.path.join(root, 'docs', 'changelog', n)), re.M)]
    dup = sorted(set(v for v in all_versions if all_versions.count(v) > 1), key=vkey)
    if dup:
        errs.append('版本号重复出现（同一版本在主文件与归档里各有一份，或拆片时重复写入）：%s'
                    % '、'.join(dup[:6]))
    sum_declared = sum(d[2] for d in declared.values()) if declared else 0
    if declared and sum_declared + len(main_vs) != len(all_versions):
        errs.append('版本数对不上：索引声明归档 %d 版 + 主文件 %d 版 = %d，实际总数 %d'
                    % (sum_declared, len(main_vs), sum_declared + len(main_vs), len(all_versions)))

    # ── 一、发布台账四要件
    lp = os.path.join(root, LEDGER)
    if not os.path.isfile(lp):
        errs.append('发布台账缺失：%s —— 没有台账就等于发布没留痕' % LEDGER)
        ledger = {'releases': []}
    else:
        try:
            ledger = json.loads(read(lp))
        except ValueError as e:
            print('❌ %s 不是合法 JSON：%s' % (LEDGER, e))
            print('\n合计：1 ERROR / 0 WARN')
            sys.exit(2)
        if ledger.get('schema') != SCHEMA:
            errs.append('台账 schema 不符：期望 %s，实为 %r' % (SCHEMA, ledger.get('schema')))

    rels = ledger.get('releases') or []
    if not rels:
        errs.append('台账里没有任何发布记录')
    else:
        vs_all = {}
        for v, d in main_vs:
            vs_all[v] = d
        for n in arc_names:
            for v, d in VRE.findall(read(os.path.join(root, 'docs', 'changelog', n))):
                vs_all.setdefault(v, d)
        for i, r in enumerate(rels):
            ver = r.get('version') or ''
            for f in ('version', 'date', 'baseline', 'fixtures', 'matrix', 'gate'):
                if not str(r.get(f) or '').strip():
                    errs.append('第 %d 条发布记录缺「%s」（四要件不许空着——空着等于没跑过）'
                                % (i + 1, f))
            if not re.match(r'^\d+\.\d+\.\d+$', ver):
                errs.append('第 %d 条 version=%r 不是 x.y.z 格式' % (i + 1, ver))
                continue
            if ver not in vs_all:
                errs.append('台账记录了 %s，但 CHANGELOG（主/归档）里没有这一版 —— 发布了没写日志' % ver)
            elif vs_all[ver] != r.get('date'):
                errs.append('台账 %s 日期 %s 与 CHANGELOG 节标题日期 %s 不一致'
                            % (ver, r.get('date'), vs_all[ver]))
        # 台账按时间倒序（首条最新）：版本号必须严格递减，防止插错位置
        for a, b in zip(rels, rels[1:]):
            va, vb = a.get('version') or '0.0.0', b.get('version') or '0.0.0'
            if vkey(va) < vkey(vb):
                errs.append('台账顺序错：%s 排在 %s 前面（台账必须首条最新、版本号递减）' % (va, vb))
        # 首条必须等于 SKILL.md version
        try:
            sk = read(os.path.join(root, 'SKILL.md'))
            m = re.search(r'^version:\s*["\']?([\d.]+)', sk, re.M)
            skv = m.group(1) if m else None
        except (IOError, OSError):
            skv = None
        if skv and rels[0].get('version') != skv:
            errs.append('SKILL.md version=%s ／ 台账首条=%s —— 版本升了没记发布，或记了没升版本'
                        % (skv, rels[0].get('version')))

    print('发布台账：%d 条记录 ｜ CHANGELOG 主文件 %d bytes / %d 版 ｜ 归档 %d 片 / %d 版'
          % (len(rels), main_bytes, len(main_vs), len(arcs), len(all_versions) - len(main_vs)))
    for e in errs:
        print('  ❌ %s' % e)
    for w in warns:
        print('  ⚠️  %s' % w)
    if errs:
        print('\n合计：%d ERROR / %d WARN —— 发布留痕或日志分片不合格' % (len(errs), len(warns)))
        sys.exit(2)
    print('\n合计：0 ERROR / %d WARN —— 四要件齐、分片不重不漏、主文件在预算内' % len(warns))


if __name__ == '__main__':
    main()
