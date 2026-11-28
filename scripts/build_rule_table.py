# -*- coding: utf-8 -*-
"""规则总表生成/校验共用内核：从脚本字面量抽取规则码，与 references/00_规则总表.md 双向对照。

设计要点（为什么不手工维护这张表）：
  规则码在 check_prompt.mjs 里是**字符串字面量**、在 audit_project.py 里是**门名字面量**，
  机器能读。人手工抄一遍 200 多行，第一次就对不齐，之后必然漂——所以表由脚本生成，
  人只负责补「说明」列；`说明` 在重生成时按码保留，不会被冲掉。
"""
import io
import os
import re

# 需要扫描的脚本（排除 selftest_*：它们复刻用例，不是判据本体）
SKIP_PREFIX = ('selftest_',)

# 语义码：'E-XXX' / 'W-XXX' 形态的字符串字面量。
# v7.0.2 修：原写法要求「整条引号里只有码」，于是 `'E-DECISIONS-EMPTY 决策流水解析出 0 条…'`
# 这种「码 + 空格 + 文案」的同字面量 idiom 全被漏收——audit_project.py 有 41 个码因此
# 从来没进过总表，而旧口径（表与扫描同一正则）两边一起漏、check_rule_table 照样绿。
# 现在允许码后面紧跟引号/空白/冒号；并禁止码以连字符结尾（避免把 'E-BEAT-' + x 的模板片段收成码）。
RE_SEM = re.compile(r"""['"]([EW]-[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*)(?:['"]|[\s：:])""")
# 项目级门：('C2. 场景时段漂移' ...) / ('D0. 锁① 声明' ...)
RE_GATE = re.compile(r"""\('((?:[A-N]|S)[0-9]{0,2}|Z|V[0-9]?)\. ([^']{1,40})'""")
# 契约核销 CT1~CT8（字面量或注释里的 CT1 均可）
RE_CT = re.compile(r"""\bCT([1-8])\b""")
# 冲突扫描 K 码：行首注释形态 "K3 绝对数字互相打架"
RE_K = re.compile(r"""\s(K[0-9]{1,2})\s+(\S.{2,120})""")

TABLE = os.path.join('references', '00_规则总表.md')

SEC_TITLES = {
    'sem': '一、语义码 E / W（按脚本分组）',
    'gate': '二、项目级检查门（`audit_project.py`）',
    'ct': '三、交付契约核销 CT1~CT8',
    'k': '四、冲突扫描 K 码（`scan_conflicts.py`）',
}


def _clip(s):
    """说明列截断到 52 字符——但**枚举类文案不许截**：文案里出现两个以上画幅/时长枚举时，
    一截就变成「半张清单」，check_skill 的 L9 会把总表当成「全量画幅列举」去比对，凭空多一条 WARN。"""
    if len(re.findall(r'\d+:\d+', s)) >= 2:
        return s[:160]
    return s[:52]


def _msg_after(line, code, window=None):
    """取码后面紧跟的那句提示文案当「说明」。两种写法都吃：
      warn('CODE', `文案`) ／ add('CODE', `文案`)      —— 同行
      issues.push({ code: 'CODE', where, msg: `文案` })  —— 文案在下面几行
    取不到就留空（渲染时补 —），绝不编一句话充数。"""
    m = re.search(re.escape("'" + code + "'") + r'|' + re.escape('"' + code + '"'), line)
    if not m:
        return ''
    tail = line[m.end():]
    q = re.match(r"""\s*,?\s*[`'"]([^`'"]{2,200})""", tail)
    if q:
        s = re.sub(r'\$\{[^}]*\}', '…', q.group(1)).strip()
        if s:
            return _clip(s)
    for l2 in (window or []):
        mm = re.search(r"""msg\s*:\s*[`'"]([^`'"]{2,200})""", l2)
        if mm:
            return _clip(re.sub(r'\$\{[^}]*\}', '…', mm.group(1)).strip())
    return ''


def collect(root):
    """返回 {(kind, code): {'script','line','label'}}"""
    rows = {}
    sdir = os.path.join(root, 'scripts')
    for name in sorted(os.listdir(sdir)):
        if not (name.endswith('.mjs') or name.endswith('.py')):
            continue
        if name.startswith(SKIP_PREFIX) or name in ('build_rule_table.py', 'check_rule_table.py'):
            continue
        path = os.path.join(sdir, name)
        text = io.open(path, encoding='utf-8').read()
        lines = text.split('\n')
        for ln, line in enumerate(lines, 1):
            for m in RE_SEM.finditer(line):
                code = m.group(1)
                if ('sem', code) not in rows:
                    rows[('sem', code)] = {'script': name, 'line': ln,
                                           'label': _msg_after(line, code, lines[ln:ln + 3])}
            if name == 'audit_project.py':
                for m in RE_GATE.finditer(line):
                    code = m.group(1)
                    rows.setdefault(('gate', code), {'script': name, 'line': ln, 'label': m.group(2).strip()})
            if name == 'audit_contract.py':
                for m in RE_CT.finditer(line):
                    code = 'CT%s' % m.group(1)
                    rows.setdefault(('ct', code), {'script': name, 'line': ln, 'label': '契约核销 CT%s' % m.group(1)})
            if name == 'scan_conflicts.py':
                m = RE_K.search(line)
                if m:
                    rows.setdefault(('k', m.group(1)), {'script': name, 'line': ln, 'label': m.group(2).strip()})
    return rows


def parse_table(root):
    """读回已有总表里的 (kind, code) → 说明"""
    p = os.path.join(root, TABLE)
    if not os.path.exists(p):
        return {}
    notes = {}
    for line in io.open(p, encoding='utf-8').read().split('\n'):
        m = re.match(r'\|\s*`([A-Z][A-Z0-9-]*)`\s*\|[^|]*\|[^|]*\|[^|]*\|\s*(.*?)\s*\|\s*$', line)
        if m:
            notes[m.group(1)] = m.group(2)
    return notes


def _sev(kind, code):
    if kind == 'sem':
        return 'E（阻断）' if code.startswith('E-') else 'W（警告）'
    if kind == 'gate':
        return '门（FAIL / WARN 自定）'
    if kind == 'ct':
        return '核销（四态）'
    return '冲突（FAIL / WARN 自定）'


def render(root, rows):
    notes = parse_table(root)
    out = ['# 00 · 规则总表（规则码唯一事实源）', '',
           '> **本表自动生成**：`python scripts/build_rule_table.py`；**漂移即红**：`python scripts/check_rule_table.py`',
           '> （任一侧多一个码、少一个码、或换了脚本归属，都报 ERROR）。',
           '>',
           '> **纪律**：新增 / 改名 / 删除任何规则码，必须重生成本表并在 `CHANGELOG.md` 记一行。',
           '> `说明` 列默认由脚本文案自动填；**要人工补写，就在说明前加「✍」**（例：`✍ 只在国内剧生效`），',
           '> 只有带 ✍ 的说明会在重生成时保留，不带 ✍ 的一律视为上次生成的旧文案、会被当前脚本文案覆盖。',
           '>',
           '> **本表不收**哪几类：`S / Q` 数字码（分镜配额与风格机检，单一事实源仍是',
           '> `分镜配额与机检规范.md` 与 `check_style.mjs` 自述）、`H3` 面的同类码（与 Seedance 面一一对应，见',
           '> `MiniMaxH3适配.md`）、以及各脚本的**退出码**（见 `工作流_交付三步.md` 的五态表）。', '',
           '## 统计（机器生成）', '',
           '| 类别 | 条数 |', '|---|---|']
    for kind in ('sem', 'gate', 'ct', 'k'):
        n = sum(1 for (kd, _c) in rows if kd == kind)
        out.append('| %s | %d |' % (SEC_TITLES[kind].split('、', 1)[1], n))
    out.append('| **合计** | **%d** |' % len(rows))
    out.append('')

    for kind in ('sem', 'gate', 'ct', 'k'):
        out.append('## ' + SEC_TITLES[kind])
        out.append('')
        if kind == 'sem':
            out.append('> 语义码是「判据名」，`E-` 一律 P0 阻断、`W-` 一律 P1/P2 提示。**同一码只记首次出现处**'
               '（唯一键是码本身）：一个判据被多个脚本复用时不重复列，否则统计会把同一判据数成两条；'
               '要查「某个码被哪几个脚本产出」，在 `scripts/` 里逐文件搜码名即可（本表不承担这个视图）；')
            out.append('')
        out.append('| 码 | 严重度 | 脚本 | 行 | 说明 |')
        out.append('|---|---|---|---|---|')
        items = sorted((c, v) for (kd, c), v in rows.items() if kd == kind)
        for code, v in items:
            note = (notes.get(code) or '').strip()
            # 只有以「✍」开头的是人工说明（重生成保留）；其余一律当上次生成的旧文案，用当前脚本的文案覆盖。
            # 这条规矩的起因：第一版把「表里的旧文案」当人工说明保留，于是截断过的旧文案永远改不回来。
            if not note.startswith('✍'):
                note = v['label'] or '—'
            out.append('| `%s` | %s | %s | %d | %s |' % (code, _sev(kind, code), v['script'], v['line'], note))
        out.append('')

    out.append('## 五、怎么用这张表')
    out.append('')
    out.append('1. **读报错**：`check_prompt.mjs` / `audit_project.py` 报了码，先在本表查到它属于哪一类、哪个脚本、严重度。')
    out.append('2. **改规则**：先在本表定位码 → 改脚本 → 重生成表 → `check_rule_table.py` 必须绿。')
    out.append('3. **加规则**：写进脚本即可（表会自动长出这一行），但**必须**同时写清 `说明` 与 CHANGELOG，否则下一轮没人知道它判什么。')
    out.append('4. **查冲突**：本表是「码存在性」的事实源；码之间的语义冲突由 `scan_conflicts.py` 的 K 码查。')
    out.append('')
    return '\n'.join(out) + '\n'


def diff(root):
    """返回 (错误列表, 警告列表)；表文件不存在时视为全缺。"""
    rows = collect(root)
    p = os.path.join(root, TABLE)
    if not os.path.exists(p):
        return ['规则总表缺失：%s 不存在，先跑 build_rule_table.py' % TABLE], []
    have = parse_table(root)
    errs = []
    for (kind, code) in sorted(rows):
        if code not in have:
            errs.append('脚本有码、总表没有：%s（%s）—— 重生成总表' % (code, rows[(kind, code)]['script']))
    for code in sorted(have):
        if not any(code == c for (_k, c) in rows):
            errs.append('总表有码、脚本没有：%s —— 码已删除或改名，同步改总表' % code)
    return errs, []


def write_table(root, text):
    """显式关闭再写盘——Windows 上 `io.open(...).write()` 的隐式关闭会让紧随其后的读拿到旧内容。"""
    path = os.path.join(root, TABLE)
    d = os.path.dirname(path)
    if not os.path.isdir(d):
        os.makedirs(d)
    with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)


def main(root, write=False):
    rows = collect(root)
    if write:
        write_table(root, render(root, rows))
        print('已生成 %s：%d 条（语义 %d / 门 %d / CT %d / K %d）' % (
            TABLE, len(rows),
            sum(1 for (k, _) in rows if k == 'sem'),
            sum(1 for (k, _) in rows if k == 'gate'),
            sum(1 for (k, _) in rows if k == 'ct'),
            sum(1 for (k, _) in rows if k == 'k')))
    return rows

if __name__ == '__main__':
    import sys
    root = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else '.')
    if os.path.basename(root).lower() == 'scripts':
        root = os.path.dirname(root)   # cwd 在 scripts/ 里时，根是父目录
    main(root, write=True)
