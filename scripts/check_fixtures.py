# -*- coding: utf-8 -*-
"""check_fixtures.py —— G3 硬断言门：好包必绿、坏包必红且点名（U13/U14）。

用途：`fixtures/manifest.json` 是本门的唯一事实源。每条用例声明「本文件 + 本工具」应当
以什么退出码结束、输出里必须出现什么、必须不出现什么。本门逐条实跑比对。

为什么要这门：全库其它门都只跑官方样例（4 个），样例全绿只能证明「这几个包过」，
证明不了「判据坏了会不会被发现」。反例是判据的反向证明——把坏包喂进去，门必须红，
而且必须红在**期望的那条码**上（红在别的码等于判据错位，不能让「反正红了」蒙过去）。

退出码：0 = 全部符合；2 = 有 ERROR（与全库其它门同口径）。
"""
import io
import json
import os
import subprocess
import sys

MANIFEST = os.path.join('fixtures', 'manifest.json')
SCHEMA = 'liqi.fixtures.v1'


def resolve_root(p):
    """cwd 在 scripts/ 里时，根应是它的父目录（run_all_checks 就在 scripts 里跑）。"""
    p = os.path.abspath(p)
    return os.path.dirname(p) if os.path.basename(p).lower() == 'scripts' else p


def _bin(name):
    """cmd[0] 里的 python / node 走解释器实际路径，避免 PATH 差异导致「工具没找到」被误判成红。"""
    if name == 'python':
        return sys.executable
    if name == 'node':
        from shutil import which
        return which('node') or which('node.exe') or 'node'
    return name


def run_gate(root, gate, case_file):
    cmd = [_bin(gate['cmd'][0])] + [c.replace('{file}', case_file) for c in gate['cmd'][1:]]
    env = dict(os.environ)
    env['PYTHONUTF8'] = '1'
    env['PYTHONIOENCODING'] = 'utf-8'
    try:
        p = subprocess.run(cmd, cwd=root, env=env, capture_output=True,
                           text=True, encoding='utf-8', errors='replace', timeout=300)
    except FileNotFoundError as e:
        return None, '工具不在 PATH：%s' % e
    except subprocess.TimeoutExpired:
        return None, '超时 300s（用例过大或工具卡死）'
    return p.returncode, (p.stdout or '') + (p.stderr or '')


def main():
    root = resolve_root(sys.argv[1] if len(sys.argv) > 1 else '.')
    if not os.path.isdir(os.path.join(root, 'scripts')):
        print('❌ 根目录里没有 scripts/：%s' % root)
        print('\n合计：1 ERROR / 0 WARN —— 路径不对，这门等于没跑')
        sys.exit(2)

    mpath = os.path.join(root, MANIFEST)
    errs, warns = [], []
    if not os.path.isfile(mpath):
        print('❌ 清单缺失：%s' % MANIFEST)
        print('\n合计：1 ERROR / 0 WARN —— 没有清单，这门等于没跑')
        sys.exit(2)
    with io.open(mpath, 'r', encoding='utf-8') as f:
        data = json.load(f)
    if data.get('schema') != SCHEMA:
        errs.append('清单 schema 不符：期望 %s，实为 %r' % (SCHEMA, data.get('schema')))
    cases = data.get('cases') or []
    if not cases:
        errs.append('清单没有任何用例')

    good = [c for c in cases if c.get('kind') == 'good']
    bad = [c for c in cases if c.get('kind') == 'bad']
    if not good:
        errs.append('缺正例：必须至少有一个 kind=good 的用例，否则「好包必绿」没人证')
    if not bad:
        errs.append('缺反例：必须至少有一个 kind=bad 的用例，否则「坏包必红」没人证')

    checked = 0
    for c in cases:
        f = c.get('file') or ''
        kind = c.get('kind') or '?'
        fp = os.path.join(root, 'fixtures', f.replace('/', os.sep))
        gates = c.get('gates') or []
        if not f or not os.path.isfile(fp):
            errs.append('%s：包文件不存在 fixtures/%s' % (kind, f))
            continue
        if not gates:
            errs.append('%s：%s 没有声明任何 gate —— 一个用例至少要对一个工具断言' % (kind, f))
            continue
        size = os.path.getsize(fp)
        if size > 2048:
            warns.append('%s：%s 体积 %d bytes 超 2KB（D1 定的最小包口径）' % (kind, f, size))
        for g in gates:
            tool = g.get('tool') or '?'
            label = '%s / %s' % (f, tool)
            if not g.get('cmd'):
                errs.append('%s：cmd 为空' % label)
                continue
            if kind == 'bad' and not (g.get('must_contain') or []):
                errs.append('%s：反例没声明 must_contain —— 红了但没点名，红在哪个码上都不知道，'
                            '这种「反正红了」不算通过' % label)
            code, out = run_gate(root, g, 'fixtures/' + f)
            checked += 1
            if code is None:
                errs.append('%s：%s' % (label, out))
                continue
            exp = g.get('expect_exit')
            exps = exp if isinstance(exp, list) else ([exp] if exp is not None else [])
            if exps and code not in exps:
                errs.append('%s：退出码 %d 不在期望集 %s（%s 用例）'
                            % (label, code, exps, '好包应绿' if kind == 'good' else '坏包应红'))
            for s in (g.get('must_contain') or []):
                if s not in out:
                    errs.append('%s：输出里没有期望片段「%s」' % (label, s))
            for s in (g.get('must_not_contain') or []):
                if s in out:
                    errs.append('%s：输出里出现了禁止片段「%s」' % (label, s))

    # 用例指令必须关日志（--no-log）：否则每跑一次就在 fixtures/ 里长出一份 .gates.jsonl，
    # 而 sync_copies 会把 fixtures 全量同步进副本——日志被当成用例文件，越跑越大。
    strays = []
    fx = os.path.join(root, 'fixtures')
    for base, dirs, files in os.walk(fx):
        for n in files:
            if n.startswith('.gates'):
                strays.append(os.path.relpath(os.path.join(base, n), root).replace(os.sep, '/'))
    if strays:
        errs.append('fixtures 里出现运行日志 %s —— 用例 cmd 必须带 --no-log（日志会被同步进副本）'
                    % '、'.join(strays))

    print('G3 fixtures 断言：用例 %d 条（正例 %d / 反例 %d）／实跑断言 %d 次'
          % (len(cases), len(good), len(bad), checked))
    for e in errs:
        print('  ❌ %s' % e)
    for w in warns:
        print('  ⚠️ %s' % w)
    if errs:
        print('\n合计：%d ERROR / %d WARN —— 判据与 fixtures 期望不一致' % (len(errs), len(warns)))
        sys.exit(2)
    print('\n合计：0 ERROR / %d WARN —— 好包全绿、坏包全红且红在期望码上' % len(warns))


if __name__ == '__main__':
    main()
