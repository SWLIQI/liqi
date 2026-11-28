#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""依赖型脚本 + 门自身 的负向自测（v7.1.2 · 批次 3）

两件事：

一、P2 三个依赖型脚本（`extract_script_docx` / `slice_reference` / `generate_emotion_curve`）
    —— 依赖缺位时必须**明确失败**，不许「跑一半」或甩 traceback：

    | 脚本 | 依赖 | 缺了会怎样 |
    |---|---|---|
    | `extract_script_docx.py` | 无（纯 stdlib：zipfile + ElementTree） | 可全路径实测 |
    | `slice_reference.py` | Pillow | 导入期就 exit；本机无 Pillow，只测「明确失败」+ 用 PIL 桩测纯函数 |
    | `generate_emotion_curve.py` | matplotlib（仅出图） | `--no-plot` 可全跑；缺包时须给出「只跑法则自检请加 --no-plot」的出路 |

二、P3 两条「门不该自证」的欠账：
    - `check_skill.mjs`：从没验过「注入违规会不会红」。本测把仓库拷进临时目录再动手，绝不碰原件。
    - `gates_dead_codes.mjs`：坏行（解析失败）必须计数，不许静默当 0 条。

用法：python scripts/selftest_dependent.py
退出码：0 全过；1 有败
"""
from __future__ import print_function

import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import extract_script_docx as EX     # noqa: E402
import generate_emotion_curve as EM  # noqa: E402

PASS = 0
FAIL = 0
SKIP = 0

W_NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def check(name, cond, detail=''):
    global PASS, FAIL
    if cond:
        PASS += 1
        print('  ✅ %s' % name)
    else:
        FAIL += 1
        print('  ❌ %s%s' % (name, ('—— ' + detail) if detail else ''))


def skip(name, why):
    global SKIP
    SKIP += 1
    print('  ○ %s（跳过：%s）' % (name, why))


def w(p, s):
    d = os.path.dirname(p)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    io.open(p, 'w', encoding='utf-8', newline='\n').write(s)


def r(p):
    return io.open(p, encoding='utf-8').read()


def run(args, cwd=None, interpreter=None):
    """跑子进程，返回 (exit, stdout+stderr)。interpreter 缺省＝当前 Python。

    v7.1.2 教训：node 脚本也必须显式传解释器——第一版统一用 sys.executable，
    结果拿 Python 去跑 `.mjs`，四条断言全红且红在「SyntaxError 的 caret 行」上，
    看着像脚本坏了，其实是测试自己叫错了人。
    """
    p = subprocess.Popen([interpreter or sys.executable] + args, cwd=cwd,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    out = p.communicate()[0].decode('utf-8', 'replace')
    return p.returncode, out


def para(t):
    return '<w:p><w:r><w:t xml:space="preserve">%s</w:t></w:r></w:p>' % t


def make_docx(path, body_xml, with_document_xml=True):
    doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
           '<w:document %s><w:body>%s</w:body></w:document>' % (W_NS, body_xml))
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        if with_document_xml:
            z.writestr('word/document.xml', doc)
        z.writestr('[Content_Types].xml', '<?xml version="1.0"?><Types/>')


DOCX_BODY = (
    para('第一场 夜 院门')
    + para('老周：「我进来了。」')
    + para('阿岚：「你终于来了。」')
    + para('老周：「别关门。」')
    + para('路人：「嗯。」')
    + '<w:tbl><w:tr><w:tc>%s</w:tc></w:tr></w:tbl>' % para('道具清单')
)


def part_docx(tmp):
    print('\n[D1] extract_script_docx.py —— 纯 stdlib，可全路径实测')
    p = os.path.join(tmp, '剧本.docx')
    make_docx(p, DOCX_BODY)

    text = EX.extract(p)
    check('D1a 段落逐行抽出、空段不产生空行',
          text.split('\n')[0] == '第一场 夜 院门' and '' not in text.split('\n'), text[:40])
    check('D1b 表格被标记成 [表格]（不冒充台词）', '[表格]' in text)

    cast = EX.derive_cast(text.split('\n'))
    check('D1c 出现 2 次的角色进 cast、只出现 1 次的不进（min_hits=2）',
          cast == ['老周'], str(cast))

    std, note = EX.to_standard(text.split('\n'), ['老周', '阿岚'])
    check('D1d 台词 + 说话人 + 语气三段式（每条台词后留空行）',
          '老周' in std and '我进来了。' in std and '\n\n' in std, note)
    check('D1e 条数进 note（台词 4 条：阿岚那句也算）', '台词 4 条' in note, note)

    # 注入：不是 docx / 缺 document.xml —— 必须给明确报错，不许 traceback
    not_zip = os.path.join(tmp, '假的.docx')
    w(not_zip, '这不是 zip')
    code, out = run([os.path.join(HERE, 'extract_script_docx.py'), not_zip])
    check('D1f 不是 zip → 退出码 1 + 「读不了」（不许 traceback）',
          code == 1 and '读不了' in out and 'Traceback' not in out, out[:120])

    no_doc = os.path.join(tmp, '空壳.docx')
    make_docx(no_doc, DOCX_BODY, with_document_xml=False)
    code, out = run([os.path.join(HERE, 'extract_script_docx.py'), no_doc])
    check('D1g 合法 zip 但缺 document.xml → 明确报错（KeyError 不许裸奔）',
          code == 1 and '读不了' in out and 'Traceback' not in out, out[:160])

    out_file = os.path.join(tmp, '标准.txt')
    code, out = run([os.path.join(HERE, 'extract_script_docx.py'), p, '--std',
                     '--cast', '老周,阿岚', '-o', out_file])
    check('D1h CLI --std 落盘 + 打印条数', code == 0 and os.path.exists(out_file)
          and '台词' in out, 'exit=%d' % code)

    # 注入：--std 但一条台词都没有 → 必须 exit 2，不许写出空文件
    flat = os.path.join(tmp, '无台词.docx')
    make_docx(flat, para('只有场景说明，没有任何引号台词。'))
    target = os.path.join(tmp, '不该存在.txt')
    code, out = run([os.path.join(HERE, 'extract_script_docx.py'), flat, '--std', '-o', target])
    check('D1i --std 却没有台词 → 退出码 2 + 提示，且不落盘空文件',
          code == 2 and not os.path.exists(target), 'exit=%d' % code)

    code, out = run([os.path.join(HERE, 'extract_script_docx.py'), os.path.join(tmp, 'nope.docx')])
    check('D1j 文件不存在 → 退出码 1', code == 1 and '读不了' in out, 'exit=%d' % code)


def part_slice(tmp):
    print('\n[D2] slice_reference.py —— 依赖 Pillow')
    try:
        import PIL  # noqa: F401
        have_pil = True
    except ImportError:
        have_pil = False

    code, out = run([os.path.join(HERE, 'slice_reference.py'), os.path.join(tmp, '卡.png')])
    if have_pil:
        skip('D2a 缺 Pillow 时明确失败', '本机已装 Pillow，反例不成立')
    else:
        check('D2a 缺 Pillow → 非 0 退出 + 明说「先装 pip install pillow」',
              code != 0 and '缺少 Pillow' in out and 'Traceback' not in out, out[:120])

    # 纯函数：用 PIL 桩导入（只测不触 Image 的几何/命名/判档逻辑）
    stub = os.path.join(tmp, '_stub')
    w(os.path.join(stub, 'PIL', '__init__.py'), 'class Image:\n    pass\n')
    code2 = ("import sys; sys.path.insert(0, %r); sys.path.insert(0, %r)\n"
             "import slice_reference as S\n"
             "print(S.main_h(1000, 0.0))\n"
             "print(S.main_h(1000, 0.12))\n"
             "print(S.crop_box((0, 0, 100, 100), 100, 100, 8, 2))\n"
             "print(S.crop_box((-20, -20, 200, 200), 100, 100, 0, 0))\n"
             "print(S.safe_name('a<b>:c'))\n"
             "print(S.safe_name('   '))\n"
             "print(S.verdict(0), '|', S.verdict(900), '|', S.verdict(10))\n"
             "print(S.estimate_face_px('face_hd', (0, 0, 10, 1000), 6))\n"
             "print(S.estimate_face_px('full', (0, 0, 10, 600), 6))\n"
             "print(S.estimate_face_px('face', (0, 0, 10, 1000), 6))\n"
             "for n in ('角色_4view.png', '角色_侧背补锚.png', '人设卡_九视图.png', '随便.png'):\n"
             "    print(S.guess_layout(n))\n"
             % (stub, HERE))
    fp = os.path.join(tmp, '_probe_slice.py')
    w(fp, code2)
    code, out = run([fp])
    lines = [l for l in out.split('\n') if l.strip()]
    ok = code == 0
    check('D2b 纯函数可导入并算出结果（不依赖真 Pillow）', ok, out[:200])
    if ok:
        want = ['1000', '880.0', '(8, 8, 92, 92)', '(0, 0, 100, 100)', 'abc', 'x',
                '无脸格，不参与锁脸（服装廓形 / 侧背结构参考） | 优秀，可直接当主身份锚 | 偏小，模型读不出五官，会自己编脸——不要用这张当身份锚',
                '900', '90', '850', '4view', 'sideback', '9view', '4view']
        got = [l.strip() for l in lines]
        for i, wv in enumerate(want):
            check('D2c.%d 纯函数输出 #%d' % (i + 1, i + 1), i < len(got) and got[i] == wv,
                  'got=%r want=%r' % (got[i] if i < len(got) else None, wv))

    # 注入：--band 越界 → 必须挡在动手之前
    fake = os.path.join(tmp, '卡_4view.png')
    w(fake, '')
    code, out = run([os.path.join(HERE, 'slice_reference.py'), fake, '--band', '0.6'])
    if have_pil:
        check('D2d --band 越界 → 明确拒绝（[0,0.5)）', code != 0 and '--band' in out, out[:120])
    else:
        check('D2d 缺依赖时 --band 越界同样不会被静默吞掉', code != 0 and ('Pillow' in out or '--band' in out),
              out[:120])


BEATS_CSV = '引子,3.0\n转折,9.2\n回落,4.2\n收束,9.0\n'


def part_emotion(tmp):
    print('\n[D3] generate_emotion_curve.py —— 依赖 matplotlib（仅出图）')
    try:
        import matplotlib  # noqa: F401
        have_mpl = True
    except ImportError:
        have_mpl = False

    beats = EM.parse_beats('3.0,5.5,9.2,4.2,9.0')
    check('D3a 纯分值串 → 5 拍，名称自动编号', len(beats) == 5 and beats[0][0] == '第 1 拍', str(beats[:2]))
    named = EM.parse_beats('引子:3，转折：9.2')
    check('D3b `名称:分值`（全角冒号/全角逗号）也认', named == [('引子', 3.0), ('转折', 9.2)], str(named))

    csv = os.path.join(tmp, 'beats.csv')
    w(csv, BEATS_CSV)
    check('D3c 两列 CSV 读成 4 拍', len(EM.load_beats_file(csv)) == 4)
    one = os.path.join(tmp, 'beats_one.csv')
    w(one, '3.0,5.5,9.2,4.2,9.0\n')
    check('D3d 单行逗号串不被吃成 1 拍（v4.8.2 老坑：5 拍）', len(EM.load_beats_file(one)) == 5)
    multi = os.path.join(tmp, 'beats_multi.csv')
    w(multi, 'B01,引子,3.0\n')
    check('D3e 多列数据取倒数第二列为名', EM.load_beats_file(multi) == [('引子', 3.0)])

    gb = os.path.join(tmp, 'beats_bad.csv')
    w(gb, 'B01,引子\n')
    code, out = run([os.path.join(HERE, 'generate_emotion_curve.py'), '--beats-file', gb, '--no-plot'])
    check('D3f 无法解析的行 → 明说第几行、期望格式，退出非 0（不许 ValueError 裸奔）',
          code != 0 and '第 1 行' in out and 'Traceback' not in out, out[:160])

    ok, lines = EM.check_laws(EM.DEFAULT_BEATS)
    check('D3g 五幕示例过四条法则', ok, '\n'.join(lines)[:200])
    flat = [('起', 5.0), ('承', 5.2), ('转', 5.0), ('合', 5.1)]
    ok2, lines2 = EM.check_laws(flat)
    check('D3h 平铺 → 法则一/三红', not ok2 and any('法则一' in l and 'FAIL' in l for l in lines2)
          and any('法则三' in l for l in lines2), '\n'.join(lines2)[:160])
    nopeak = [('起', 3.0), ('承', 2.0), ('转', 1.0)]
    ok3, lines3 = EM.check_laws(nopeak)
    check('D3i 无波峰 → 法则二记 SKIP 而不是假 PASS', not ok3 and any('[SKIP] 法则二' in l for l in lines3))
    low = [('起', 2.0), ('承', 9.2), ('转', 4.0), ('合', 9.0)]
    ok4, lines4 = EM.check_laws(low)
    check('D3j 开局只有 2.0 → 法则四红（旧版文档写了代码没查）',
          not ok4 and any('法则四' in l and 'FAIL' in l for l in lines4))

    code, out = run([os.path.join(HERE, 'generate_emotion_curve.py'), '--no-plot'])
    check('D3k --no-plot 出法则自检、退出码 0（无 matplotlib 也能用）',
          code == 0 and '法则一' in out, 'exit=%d' % code)
    code, out = run([os.path.join(HERE, 'generate_emotion_curve.py'), '--beats', '5,5,5', '--no-plot'])
    check('D3l 自检不过 → 退出码 1（不是画完就算成功）', code == 1, 'exit=%d' % code)

    if have_mpl:
        skip('D3m 缺 matplotlib 时给出 --no-plot 出路', '本机已装 matplotlib，反例不成立')
    else:
        code, out = run([os.path.join(HERE, 'generate_emotion_curve.py'), '--out', os.path.join(tmp, 'c.png')])
        check('D3m 缺 matplotlib 且未加 --no-plot → 明说「缺 matplotlib / 加 --no-plot」',
              code != 0 and 'matplotlib' in out and '--no-plot' in out and 'Traceback' not in out, out[:140])


def part_check_skill(tmp):
    print('\n[E1] check_skill.mjs —— 注入违规必须红（拷临时目录，不碰原件）')
    dst = os.path.join(tmp, 'repo')
    shutil.copytree(ROOT, dst, ignore=shutil.ignore_patterns('__pycache__', '*.pyc', '.git'))

    code, out = run([os.path.join(HERE, 'check_skill.mjs'), '.'], cwd=dst, interpreter='node')
    check('E1a 干净副本 → 0 ERROR（对照组，否则后面的红说明不了什么）',
          code == 0 and '0 ERROR' in out.replace('合计：', ''), 'exit=%d' % code)

    # 注入 ①：删掉一份被 SKILL.md 引用的文件
    victim = os.path.join(dst, 'references', '00_规则总表.md')
    os.remove(victim)
    code, out = run([os.path.join(HERE, 'check_skill.mjs'), '.'], cwd=dst, interpreter='node')
    check('E1b 引用的文件被删 → ERROR「路径不存在」+ 退出码 1',
          code == 1 and '路径不存在' in out, out.split('\n')[-3] if out else '')
    shutil.copy2(os.path.join(ROOT, 'references', '00_规则总表.md'), victim)

    # 注入 ②：SKILL 版本号改成没发过的新号
    sk = os.path.join(dst, 'SKILL.md')
    txt = r(sk)
    # 版本号不写死：写死的话每次发版这条注入都会静默失效（v7.1.2 撞过）
    bumped = re.sub(r'version:\s*"[^"]+"', 'version: "9.9.9"', txt, count=1)
    w(sk, bumped)
    code, out = run([os.path.join(HERE, 'check_skill.mjs'), '.'], cwd=dst, interpreter='node')
    check('E1c SKILL 版本与 CHANGELOG 首条不一致 → ERROR「版本不同步」+ 退出码 1',
          code == 1 and '版本不同步' in out, out.split('\n')[-3] if out else '')

    # 注入 ③：把脚本计数改错一位 —— README 漂移必须报 WARN
    rd = os.path.join(dst, 'README.md')
    t2 = re.sub(r'\d+ 个机械校验与工具脚本', '99 个机械校验与工具脚本', r(rd), count=1)
    w(rd, t2)
    code, out = run([os.path.join(HERE, 'check_skill.mjs'), '.'], cwd=dst, interpreter='node')
    check('E1d README 计数漂移 → WARN「README 计数漂移」', 'README 计数漂移' in out, out.split('\n')[-3] if out else '')


def part_dead_codes(tmp):
    print('\n[E2] gates_dead_codes.mjs —— 坏行必须计数，不许当 0')
    d = os.path.join(tmp, 'logs')
    # 真实 schema：codes 是 {码: 次数} 的对象，skips 是数字（不是数组）
    rec = [
        {'tool': 'check_prompt.mjs', 'ts': '2026-11-20T10:00:00', 'origin': 'real',
         'codes': {'E-BEAT-LINE-MISSING': 1}, 'skips': 0},
        {'tool': 'check_prompt.mjs', 'ts': '2026-11-21T10:00:00', 'origin': 'real',
         'codes': {'W-INLINE-WARN': 2}, 'skips': 1},
    ]
    body = json.dumps(rec[0], ensure_ascii=False) + '\n' + '{坏行\n' + json.dumps(rec[1], ensure_ascii=False) + '\n'
    w(os.path.join(d, '.gates.jsonl'), body)

    p = subprocess.Popen(['node', os.path.join(HERE, 'gates_dead_codes.mjs'), d, '--json'],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    out = p.communicate()[0].decode('utf-8', 'replace')
    check('E2a 退出码 0（统计器不是门）', p.returncode == 0, 'exit=%d' % p.returncode)
    try:
        js = json.loads(out)
    except ValueError:
        js = None
    check('E2b --json 可机读', js is not None, out[:120])
    if js:
        check('E2c 坏行计数 = 1（不是静默丢弃）', js['data']['malformed'] == 1, str(js['data']))
        check('E2d 好行照常入账（records=2 / real=2）',
              js['data']['records'] == 2 and js['data']['origins']['real'] == 2, str(js['data']))
        check('E2e skip 信号按次数累加（skips:1 → 1）', js['data']['skipSignals'] == 1, str(js['data']))
        fired = {x['code']: x['n'] for x in js.get('fired', [])}
        check('E2f 响过的码带次数汇总（W-INLINE-WARN = 2）', fired.get('W-INLINE-WARN') == 2, str(fired))

    p = subprocess.Popen(['node', os.path.join(HERE, 'gates_dead_codes.mjs'), d],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    out = p.communicate()[0].decode('utf-8', 'replace')
    check('E2g 人读报表里「解析失败 1 条」露头', '解析失败 1' in out, out[:80])

    empty = os.path.join(tmp, 'empty')
    os.makedirs(empty)
    p = subprocess.Popen(['node', os.path.join(HERE, 'gates_dead_codes.mjs'), empty],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    out = p.communicate()[0].decode('utf-8', 'replace')
    check('E2h 没有日志 → 退出码 2（「没测」不是「没死码」）',
          p.returncode == 2 and '没找到任何' in out, 'exit=%d' % p.returncode)


def main():
    global FAIL
    tmp = tempfile.mkdtemp(prefix='liqi_dep_')
    keep = False
    try:
        part_docx(tmp)
        part_slice(tmp)
        part_emotion(tmp)
        part_check_skill(tmp)
        part_dead_codes(tmp)
    except Exception as e:  # 自测自己崩了也要说清楚，而不是静默 0
        keep = True
        FAIL += 1
        print('  ❌ 自测异常：%r（现场保留：%s）' % (e, tmp))
    finally:
        if not keep:
            shutil.rmtree(tmp, ignore_errors=True)

    print('\n依赖型 + 门负向自测：%d 通过 / %d 败 / %d 跳过' % (PASS, FAIL, SKIP))
    return 1 if FAIL else 0


if __name__ == '__main__':
    sys.exit(main())
