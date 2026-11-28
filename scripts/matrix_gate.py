# -*- coding: utf-8 -*-
"""matrix_gate.py —— 三模型面矩阵门（G4 · v7.0.0）。

## 这道门要回答什么

v6.25.0 之前的「全绿」都是**四个样例各跑一遍**得出的。它证明的是「这几个包过」，
证不了另一件更要紧的事：**判据换个面还成不成立**。
实测就有反例——`check_prompt_h3.mjs` 拿去跑 2.5 面的黄金样例，退出码 1（满屏「缺 H3 字段」）。
如果只看退出码，会得出「黄金样例挂了」的假结论；真相是**这道门不属于这个面**。

所以矩阵的口径不是「三平台跑三遍」（`audit_risk` 一份词表覆盖即梦/豆包/可灵，跑三遍输出完全相同，
那不叫矩阵，叫复制粘贴），而是**面 × 门 × 样例**：

- 面：2.0 / 2.5 / H3（包内【三锁】/【模型版本】声明，机读）
- 门：check_prompt（面无关）/ check_prompt_h3（H3 专用）/ audit_risk / audit_literal
- 每格必须有一个 verdict：`ok`、`error`，或 `n/a` **附理由**。
- 某面无正式样例时，不许留空、不许默绿，必须写 `no-sample` + 覆盖来源 + 替代手段（U20 降级协议同口径）。

## 两种模式

    python scripts/matrix_gate.py --build      # 跑四份官方样例，写 release/matrix.json，打印表
    python scripts/matrix_gate.py --verify     # 校验已记录的矩阵没过期、没撒谎（run_all_checks 用这个）

`--verify` 会**重跑 check_prompt** 并比对记录里的 error/ warning 数：
判据一改而矩阵没重录，这一步当场红。这就是「矩阵」与「一张漂亮的表」的差别。

退出码：0 = 合格；2 = 不合格 / 用法错误。
"""
from __future__ import print_function

import io
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MATRIX = os.path.join(ROOT, 'release', 'matrix.json')

PACKS = [
    ('examples/黄金样例_A2_夜巡/包.md', 'A2 夜巡'),
    ('examples/黄金样例_E01S02/包.md', 'E01S02'),
    ('examples/实战_梦中人_场1/包.md', '梦中人 场1'),
    ('examples/实战_圆桌2x0_EP01/包.md', '圆桌 2x0'),
    ('examples/黄金样例_H3_最小/包.md', 'H3 最小基准'),
]
FACES = ['2.0', '2.5', 'H3']
GATES = ['check_prompt', 'check_prompt_h3', 'audit_risk', 'audit_literal']
FACE_ONLY = {'check_prompt_h3': ['H3'], 'check_prompt': ['2.0', '2.5']}   # 专用门按面分流：H3 走 h3 门，2.x 走主门


def read_text(p):
    with io.open(p, 'r', encoding='utf-8', errors='replace') as f:
        return f.read()


def read_json(p):
    return json.loads(read_text(p))


def find_exe(names):
    for n in names:
        for d in os.environ.get('PATH', '').split(os.pathsep):
            for ext in ('.exe', '.cmd', ''):
                cand = os.path.join(d, n + ext)
                if os.path.isfile(cand):
                    return cand
    return names[0]


def detect_face(text, fname=''):
    """与 check_prompt.mjs:detectModelVersion 同序：声明位 → 三锁行 → 全文型号串。

    H3 必须先于 2.5 / 2.0 认（「H3 Max」不能被降级成 H3，也不能被 2.x 抢走）。
    认不出返回 None —— 认不出就是认不出，不许兜底成 2.0（那会把「没声明」伪装成「声明了 2.0 面」）。
    """
    if not text:
        return None
    # ① 声明位
    m = re.search(r'【模型版本】\s*[:：]\s*([^\n｜|]+)', text)
    decl = (m.group(1) if m else '')
    # ② 三锁行
    m2 = re.search(r'【三锁】[^\n]*', text)
    lock = (m2.group(0) if m2 else '')
    for src in (decl, lock, text[:4000]):
        s = src.upper()
        if 'H3' in s:
            return 'H3'
        if '2.5' in s:
            return '2.5'
        if '2.0' in s or 'SEEDANCE 2.0' in s:
            return '2.0'
    return None


PY_GATES = ('audit_risk', 'audit_literal')


def run_gate(gate, pkg):
    ext = '.py' if gate in PY_GATES else '.mjs'
    script = os.path.join(HERE, gate + ext)
    exe = find_exe(['python', 'python3']) if ext == '.py' else find_exe(['node', 'nodejs'])
    argv = [exe, script, pkg, '--no-log']
    env = dict(os.environ)
    env['PYTHONUTF8'] = '1'
    env['PYTHONIOENCODING'] = 'utf-8'
    env['LIQI_ORIGIN'] = 'selftest'
    p = subprocess.run(argv, cwd=ROOT, env=env, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    out = (p.stdout or '') + (p.stderr or '')
    return p.returncode, out


def parse_verdict(gate, code, out):
    """分档必须与 audit_all.py 一致，否则矩阵会把「候选」当成「阻断」。

    v6.20.x 的 `parse_literal/parse_risk`（audit_all.py:99-111）把这两门一律判 **warn**：
    audit_literal「只报候选，不判真伪」、audit_risk 的 🟠/🟡 只是建议降冲击。
    第一版矩阵按退出码一刀切（exit 2 = error），当场把圆桌样例的 1 条 F 类候选
    和 10 分风险报成「error」——正是这道门要防的假红。
    """
    m = re.search(r'(\d+)\s*error\s*/\s*(\d+)\s*warning', out)
    if m:
        e, w = int(m.group(1)), int(m.group(2))
        return {'verdict': 'error' if e else ('warn' if w else 'ok'), 'error': e, 'warning': w}
    m = re.search(r'候选总数\s*[:：]\s*(\d+)', out)
    if m:
        n = int(m.group(1))
        return {'verdict': 'warn' if n else 'ok', 'candidates': n,
                'severity_note': '候选 ≠ 阻断（脚本只报候选，须人工判；与 audit_all 同档）'}
    m = re.search(r'合计风险分\s*[:：]\s*(\d+)', out)
    if m:
        n = int(m.group(1))
        sev = 'error' if '\U0001f534' in out else ('warn' if n else 'ok')
        return {'verdict': sev, 'risk': n,
                'severity_note': '无 🔴 时风险分为建议级（与 audit_all 同档）'}
    return {'verdict': 'error' if code not in (0,) else 'ok', 'exit': code,
            'severity_note': '未解析到结果行，按退出码兜底'}


def build():
    cells, faces = [], {f: {'packs': [], 'gates': {}} for f in FACES}
    for rel, label in PACKS:
        pkg = os.path.join(ROOT, rel.replace('/', os.sep))
        if not os.path.isfile(pkg):
            print('❌ 找不到样例 %s' % rel)
            return 2
        face = detect_face(read_text(pkg), label)
        if face is None:
            print('❌ %s 认不出版本面 —— 面不明则判据无从适用，不许默认 2.0' % label)
            return 2
        faces[face]['packs'].append(label)
        row = {'pack': label, 'path': rel, 'face': face, 'gates': {}}
        for g in GATES:
            only = FACE_ONLY.get(g)
            if only and face not in only:
                row['gates'][g] = {'verdict': 'n/a',
                                   'reason': '%s 是 %s 面专用门，%s 面跑它会出假红（见 wrong_face_probe 实测）；按面分流，不按退出码一刀切'
                                   % (g, ' / '.join(only), face),
                                   'measured_wrong_face': None}
                continue
            code, out = run_gate(g, pkg)
            row['gates'][g] = parse_verdict(g, code, out)
            row['gates'][g]['exit'] = code
        cells.append(row)
        print('  %-14s 面=%-4s %s' % (label, face, '  '.join(
            '%s:%s' % (g, row['gates'][g]['verdict']) for g in GATES)))

    # 面的覆盖结论 + 无样例面的降级说明
    for f in FACES:
        if faces[f]['packs']:
            faces[f]['status'] = 'green'
            faces[f]['note'] = '有正式样例 %d 份，面 × 门全格实测' % len(faces[f]['packs'])
        else:
            faces[f]['status'] = 'no-sample'
            faces[f]['reason'] = '包内没有 H3 面的正式样例（四份样例均为 2.0 / 2.5 面）'
            faces[f]['fallback'] = 'H3 面判据由 selftest_check_prompt_h3.mjs 承担（三字段 vs 六段式 / # mode: / h3max 下限），无正式包 → 显式不适用，不伪装通过'
            faces[f]['evidence'] = 'scripts/selftest_check_prompt_h3.mjs'
            faces[f]['recorded'] = True

    # 反证：H3 门在非 H3 面上确实会误红（把「不属于这个面」与「包坏了」区分开）
    probe = None
    for row in cells:
        if row['face'] != 'H3':
            pkg = os.path.join(ROOT, row['path'].replace('/', os.sep))
            code, out = run_gate('check_prompt_h3', pkg)
            probe = {'pack': row['pack'], 'face': row['face'], 'exit': code,
                     'conclusion': 'H3 专用门在 %s 面退出码 %d —— 属「门不属于这个面」，不是包挂了；矩阵因此按面分流，不按退出码一刀切' % (row['face'], code)}
            break
    doc = {
        'schema': 'liqi.matrix.v1',
        'updated': __import__('datetime').date.today().isoformat(),
        'note': '面 × 门 × 样例矩阵。口径：面无关门全跑；专用门按面分流；无样例面显式降级并记覆盖来源。',
        'faces': faces,
        'cells': cells,
        'wrong_face_probe': probe,
    }
    os.makedirs(os.path.dirname(MATRIX), exist_ok=True)
    with io.open(MATRIX, 'w', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps(doc, ensure_ascii=False, indent=2) + '\n')
    print('\n已写入 release/matrix.json（%d 格 / %d 面）' % (len(cells) * len(GATES), len(FACES)))
    return 0 if not any(c['gates'][g]['verdict'] == 'error' for c in cells for g in GATES) else 2


def verify(matrix_path=None):
    """校验记录：面识别仍一致、check_prompt 数字仍一致、n/a 有理由、无样例面有交付。**

    重跑 check_prompt 是本门的核心——矩阵是「实测记录」，不是「手写的表」。
    """
    mp = matrix_path or MATRIX
    try:
        doc = read_json(mp)
    except (IOError, OSError, ValueError) as e:
        print('❌ 读不到 %s：%s' % (mp, e))
        return 2
    if doc.get('schema') != 'liqi.matrix.v1':
        print('❌ matrix schema 不符：%r' % doc.get('schema'))
        return 2
    errs = []
    cells = doc.get('cells') or []
    if len(cells) != len(PACKS):
        errs.append('矩阵记录 %d 例，官方样例 %d 份 —— 记录漏了样例' % (len(cells), len(PACKS)))
    faces = doc.get('faces') or {}
    for f in FACES:
        if f not in faces:
            errs.append('面「%s」未登记 —— 三面矩阵少一面就不叫矩阵' % f)
    seen = set()
    for row in cells:
        label, rel = row.get('pack'), row.get('path')
        pkg = os.path.join(ROOT, (rel or '').replace('/', os.sep))
        if not os.path.isfile(pkg):
            errs.append('%s 记录的样例路径不存在：%r' % (label, rel))
            continue
        live = detect_face(read_text(pkg))
        if live != row.get('face'):
            errs.append('%s 面漂移：记录 %r / 实测 %r（包改了或认面规则改了，矩阵必须重录）'
                        % (label, row.get('face'), live))
        seen.add(row.get('face'))
        for g in GATES:
            cell = (row.get('gates') or {}).get(g)
            if not isinstance(cell, dict) or not cell.get('verdict'):
                errs.append('%s × %s 空着 —— 每格必须有 verdict（绿 / 红 / 不适用+理由）' % (label, g))
            elif cell['verdict'] == 'n/a' and not str(cell.get('reason') or '').strip():
                errs.append('%s × %s 标了不适用却没写理由（不适用不是免检）' % (label, g))
        # 重跑面无关门，比对数字（判据一改而矩阵没重录，这里当场红）
        for g in ('check_prompt', 'audit_risk', 'audit_literal'):
            if g not in GATES:
                continue
            code, out = run_gate(g, pkg)
            live_v = parse_verdict(g, code, out)
            rec = (row.get('gates') or {}).get(g) or {}
            for key in ('error', 'warning', 'risk', 'candidates'):
                if rec.get(key) is not None and live_v.get(key) != rec.get(key):
                    errs.append('%s %s %s 数 %r → 实测 %r：判据改了而矩阵没重录'
                                % (label, g, key, rec.get(key), live_v.get(key)))
    for f in FACES:
        info = faces.get(f) or {}
        if info.get('status') == 'no-sample':
            if not str(info.get('reason') or '').strip():
                errs.append('面无样例「%s」没写 reason' % f)
            if not str(info.get('fallback') or '').strip():
                errs.append('面无样例「%s」没写 fallback（降级要说明拿什么替代）' % f)
            if not str(info.get('evidence') or '').strip():
                errs.append('面无样例「%s」没写 evidence（覆盖来源）' % f)
            if info.get('recorded') is not True:
                errs.append('面无样例「%s」recorded 不为 true' % f)
        elif info.get('status') == 'green':
            if not (info.get('packs') or []):
                errs.append('面「%s」自称 green 却没有任何样例' % f)
    # 面覆盖完整性：三面都要有结论（green / no-sample），且实际出现的面必须被登记
    for f in sorted(seen):
        if f and f not in faces:
            errs.append('样例出现了面 %r，但矩阵没登记这一面' % f)
    probe = doc.get('wrong_face_probe') or {}
    if not probe.get('conclusion'):
        errs.append('缺「错面误红」反证 —— 没有它，三面矩阵分不清「门不属于这个面」和「包挂了」')

    if errs:
        print('合计：%d 败 —— 三模型面矩阵不合格（逐条见上）' % len(errs))
        for e in errs:
            print('  ❌ %s' % e)
        return 2
    print('合计：0 败 —— %d 例 × %d 门 / %d 面：面识别一致、记录数字与实测一致、不适用均有理由、无样例面有覆盖来源'
          % (len(cells), len(GATES), len(FACES)))
    return 0


def main(argv):
    mode = [a for a in argv[1:]]
    mp = None
    i = 1
    while i < len(argv):
        if argv[i] == '--matrix' and i + 1 < len(argv):
            mp = argv[i + 1]
            i += 2
            continue
        i += 1
    if '--build' in mode:
        return build()
    if '--verify' in mode or len([a for a in mode if a.startswith('--')]) == 0:
        return verify(mp)
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
