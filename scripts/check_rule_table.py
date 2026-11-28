# -*- coding: utf-8 -*-
"""check_rule_table.py —— 规则总表 ↔ 脚本 双向对照（U15）。

用途：`references/00_规则总表.md` 是规则码的唯一事实源。本门证明它与脚本一致：
  · 脚本里有的码，总表漏了 → ERROR（新增规则没重生表）
  · 总表里有的码，脚本里没有 → ERROR（码删了/改名了，表没同步）
  · 表文件缺失 → ERROR

退出码：0 = 一致；2 = 有 ERROR（与全库其它门同口径）。
"""
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_rule_table as B


def resolve_root(p):
    """cwd 在 scripts/ 里时，根应是它的父目录（run_all_checks 就在 scripts 里跑）。"""
    p = os.path.abspath(p)
    return os.path.dirname(p) if os.path.basename(p).lower() == 'scripts' else p


def main():
    root = resolve_root(sys.argv[1] if len(sys.argv) > 1 else '.')
    if not os.path.isdir(os.path.join(root, 'scripts')):
        print('❌ 根目录里没有 scripts/：%s' % root)
        print('\n合计：1 ERROR / 0 WARN —— 路径不对，这门等于没跑')
        sys.exit(2)
    errs, warns = B.diff(root)
    rows = B.collect(root)
    print('规则总表一致：脚本侧 %d 个码 ／ 总表侧 %d 行'
          % (len(rows), len(B.parse_table(root))))
    for e in errs:
        print('  ❌ %s' % e)
    for w in warns:
        print('  ⚠️ %s' % w)
    if errs:
        print('\n合计：%d ERROR / %d WARN —— 总表与脚本不一致' % (len(errs), len(warns)))
        sys.exit(2)
    print('\n合计：0 ERROR / %d WARN —— 一致（不多一个码，不少一个码）' % len(warns))


if __name__ == '__main__':
    main()
