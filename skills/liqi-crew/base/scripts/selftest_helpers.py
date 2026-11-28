#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""解析器自测（v7.1.1 · 批次 2）

这五个脚本不是门，是**搬运工**：把 md / json / H3 包翻译成下游吃的格式。
它们改坏了没有任何门会报警 —— 看板照样出得来、节拍清单照样生得成，
只是里面的镜数、时长、说话人、卡片切分悄悄走形。所以只能靠自己盯着。

| 脚本 | 栽过的坑 |
|---|---|
| `build_board_lite.py` | 围栏里的镜块整档 0 段（v6.7）；「【画幅】：16:9  【模型版本】：2.5」同行双锁被贪婪吞成一把（4.8.3 D1） |
| `h3pkg_to_board_src.py` | 逐镜时间码缺一个 → 该镜 `end` 静默取 0；正文里没有 `[Shot n]` 时不许瞎编镜 |
| `script_json_to_liqi.py` | 台词里的「｜」会破坏四段解析；`--ep` 越界还在写半份文件 |
| `check_scene_prompt.py` | 多视角卡缺「硬性不变量」＝四格漂移（2026-11-04 返工根因）；「见统一/同上」是投喂块不能自包含 |
| `dedupe_style.py` | 词表按风格取，切错作用区间会**全文替换**（把围栏外的说明也改了） |

每组都配一条「注入坏输入 → 必须红」，只在临时目录里造文件。

用法：python scripts/selftest_helpers.py
退出码：0 全过；1 有败
"""
from __future__ import print_function

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import build_board_lite as BB         # noqa: E402
import h3pkg_to_board_src as H3       # noqa: E402
import script_json_to_liqi as SJ      # noqa: E402
import check_scene_prompt as CSP      # noqa: E402
import dedupe_style as DS             # noqa: E402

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


BOARD_MD = '''# 测试项目

【画幅】：16:9  【模型版本】：2.5

## P0A · 创作基准
| 项 | 内容 |
| --- | --- |
| 投放面 | 2.5 |

## P2 · 资产清单
| 类 | 编码 | 名字 | 出图 | @图片1 |
| --- | --- | --- | --- | --- |
| 人 | @CHR-甲 | 甲 | 4 View | 图片1 |
| 景 | @LOC-院 | 院门 | 单视图 | 图片2 |

## P4 · 投喂提示词
镜 1｜开门（3s）
【时间轴】0-3s：[镜头1] 中景 门被推开
[3-5秒] 近景 手停在门上

## 附：拍摄注意
整段未归区正文都要原样出现在看板上。
'''


def part_board(tmp):
    print('\n[1] build_board_lite.py —— 看板源 md → 数据 / HTML')
    md = os.path.join(tmp, 'board.md')
    w(md, BOARD_MD)
    d = BB.parse_md(r(md))

    check('B1a `# ` 首行成为看板标题', d['title'] == '测试项目', d['title'])
    check('B1b 同行双锁各归位（4.8.3 D1 回归）',
          d['meta']['画幅'] == '16:9' and d['meta']['模型版本'] == '2.5', str(d['meta']))

    shots = [s for seg in d['segments'] for s in seg['shots']]
    check('B1c 裸文本镜块标题被认成一段', len(d['segments']) == 1, '%d 段' % len(d['segments']))
    check('B1d 两种时间戳写法都拆出镜（【时间轴】前缀 + 裸 [起-止秒]）',
          len(shots) == 2, '拆出 %d 镜' % len(shots))
    if len(shots) == 2:
        check('B1e 秒值换算正确 0-3 / 3-5',
              (shots[0]['start'], shots[0]['end'], shots[1]['start'], shots[1]['end'])
              == (0.0, 3.0, 3.0, 5.0), str([(s['start'], s['end']) for s in shots]))
        check('B1f `[镜头N]` 前缀被剥掉，卡片只留景别·动作',
              shots[0]['text'].startswith('中景'), shots[0]['text'])

    check('B1g 自定义列序的资产表按表头别名归位（出图 → view）',
          len(d['assets']) == 2 and d['assets'][0]['view'] == '4 View' and d['assets'][0]['img'] == '图片1',
          str(d['assets'][:1]))
    check('B1h 未归区章节不丢（K-lite-6）',
          any('附：拍摄注意' == e['title'] for e in d['extras']), str([e['title'] for e in d['extras']]))

    # 注入：坏时间戳必须记 WARN，不许静默当 0
    bad = os.path.join(tmp, 'bad.md')
    w(bad, BOARD_MD.replace('[3-5秒] 近景 手停在门上', '[3-abc秒] 近景 手停在门上'))
    d2 = BB.parse_md(r(bad))
    warns = [w_ for seg in d2['segments'] for w_ in seg['warnings']]
    check('B1i 坏时间戳 → 记 WARN 而不是静默算出 0', len(warns) >= 1, str(warns))
    check('B1j 坏时间戳的镜不混进镜头表',
          sum(len(seg['shots']) for seg in d2['segments']) == 1)

    # 注入：缺锁必须降级「未锁定」，不许瞎猜
    nolock = os.path.join(tmp, 'nolock.md')
    w(nolock, '# 无锁项目\n\n正文\n')
    d3 = BB.parse_md(r(nolock))
    check('B1k 缺画幅/模型版本锁 → 降级「未锁定」（K-lite-2）',
          d3['meta']['画幅'] == '未锁定' and d3['meta']['模型版本'] == '未锁定', str(d3['meta']))

    # 围栏内镜块（v6.7 整档 0 段的老坑）
    fenced = os.path.join(tmp, 'fenced.md')
    w(fenced, '# 围栏项目\n\n## P4 · 投喂提示词\n\n```text\n镜 2｜回声（4s）\n【时间轴】0-4s：中景 回声落下\n```\n')
    d4 = BB.parse_md(r(fenced))
    check('B1l 围栏内的「镜 N｜」也能起段（v6.7 老坑）',
          len(d4['segments']) == 1 and len(d4['segments'][0]['shots']) == 1,
          '%d 段 / %d 镜' % (len(d4['segments']), sum(len(s['shots']) for s in d4['segments'])))

    # CLI
    out = os.path.join(tmp, 'board.html')
    code = subprocess.call([sys.executable, os.path.join(HERE, 'build_board_lite.py'), md, '--out', out],
                           stdout=subprocess.DEVNULL)
    check('B1m CLI 正常编译并落盘 HTML', code == 0 and os.path.exists(out), 'exit=%d' % code)
    check('B1n HTML 里带得到镜文（不是空壳）', '门被推开' in r(out))
    code = subprocess.call([sys.executable, os.path.join(HERE, 'build_board_lite.py'),
                            os.path.join(tmp, 'nope.md')], stdout=subprocess.DEVNULL)
    check('B1o 源文件不存在 → 退出码 1（不是 0 也不是崩）', code == 1, 'exit=%d' % code)


H3_PKG = '''## 〇 风格锚
墨。

### U03｜门槛（8s）
【核心意图】守住门。
detailed_description:
[Shot 1] At 00:00.000, the shot cuts to a narrow door. Light falls across the lintel.
[Shot 2] At 00:04.000, the shot cuts to a hand pressed on the door.
overall_soundscape: 风声
non_diegetic_music: 无
——
【镜头参数】8s
【运镜约束】固定机位
'''


def part_h3(tmp):
    print('\n[2] h3pkg_to_board_src.py —— H3 包 → 看板源')
    pkg = os.path.join(tmp, 'pkg.md')
    w(pkg, H3_PKG)
    units = H3.parse_units(r(pkg))
    check('B2a 单元标题/时长解析（U03 / 8s）',
          len(units) == 1 and units[0]['num'] == '03' and units[0]['dur'] == 8, str(units[:1]))
    check('B2b `——` 之后的参数行不进正文、单独归 params',
          'overall_soundscape' in units[0]['body'] and '镜头参数' not in units[0]['body']
          and any('镜头参数' in p for p in units[0]['params'])
          and not any(p == '——' for p in units[0]['params']), str(units[0]['params']))

    shots = H3.shots_of(units[0])
    check('B2c 逐镜时间码解析出 2 镜', len(shots) == 2, '%d 镜' % len(shots))
    if len(shots) == 2:
        check('B2d 镜末时间由下一镜起点决定（0→4），末镜收到单元时长（4→8）',
              (shots[0]['start'], shots[0]['end'], shots[1]['end']) == (0.0, 4.0, 8.0),
              str([(s['start'], s['end']) for s in shots]))
        check('B2e 描述首句化：时间码与 `the shot cuts to` 都剥掉、按句号断',
              shots[0]['text'] == 'a narrow door' and 'At 00' not in shots[0]['text'],
              shots[0]['text'])

    # 注入：没有 [Shot n] 就一个镜都不许编
    d = units[0]
    d2 = dict(d, body='detailed_description:\n一片空白，没有镜标记。\noverall_soundscape: 静\n')
    check('B2f 正文无 `[Shot n]` → 0 镜（不瞎编）', H3.shots_of(d2) == [])

    # 注入：没有时长的单元 → dur=None，末镜 end 退 0，必须能被下游看见
    units2 = H3.parse_units('### U07｜无时长\n【核心意图】x\n')
    check('B2g 缺时长的单元 dur 为 None（不是偷偷给个默认值）', units2[0]['dur'] is None,
          str(units2[0]['dur']))

    # CLI 落盘
    out = os.path.join(tmp, 'src.md')
    code = subprocess.call([sys.executable, os.path.join(HERE, 'h3pkg_to_board_src.py'), pkg, '--out', out],
                           stdout=subprocess.DEVNULL)
    check('B2h CLI 产出看板源 md', code == 0 and os.path.exists(out), 'exit=%d' % code)
    if os.path.exists(out):
        src = r(out)
        check('B2i 映射出的源里逐镜行带 `[起-止]` 且正文原样',
              'narrow door' in src and '0-4' in src.replace(' ', '').replace('—', '-'), src[:0] or '')
    code = subprocess.call([sys.executable, os.path.join(HERE, 'h3pkg_to_board_src.py'),
                            os.path.join(tmp, 'nope.md')], stdout=subprocess.DEVNULL)
    check('B2j 包不存在 → 非 0 退出', code != 0, 'exit=%d' % code)


SCRIPT_JSON = {
    'source': '测试剧',
    'episodes': [{
        'ep': 1, 'targetSeconds': 90, 'hook': '钩子|竖线', 'cliff': '悬念',
        'scenes': [{
            'sceneId': 'S02', 'lighting': '夜', 'characters': ['C01', 'C02'],
            'flow': [
                {'action': '推开|木门'},
                {'speaker': 'C01', 'line': '我进来了。', 'delivery': '低沉'},
            ],
        }],
    }],
}
CAST_JSON = {'characters': [{'name': '老周'}, {'name': '阿岚'}]}


def part_script_json(tmp):
    print('\n[3] script_json_to_liqi.py —— shuohao → liqi 桥接')
    sj = os.path.join(tmp, 'script.json')
    cast = os.path.join(tmp, 'cast.json')
    w(sj, json.dumps(SCRIPT_JSON, ensure_ascii=False))
    w(cast, json.dumps(CAST_JSON, ensure_ascii=False))

    sp = SJ.build_speaker_map(CAST_JSON)
    check('B3a 角色码按数组序号+1 映射', sp.get('C01') == '老周' and sp.get('C02') == '阿岚', str(sp))
    check('B3b cast 缺位 → 空映射（保留角色码，不瞎替换）', SJ.build_speaker_map(None) == {})

    ep = dict(SCRIPT_JSON['episodes'][0], _source='测试剧')
    beats, script = SJ.convert_episode(ep, 1, sp)
    check('B3c 节拍从 P01 起连续编号', beats[2].startswith('P01｜'), beats[2][:20])
    check('B3d 动作/台词都进节拍，类型标注正确',
          beats[2].endswith('｜动作') and beats[3].endswith('｜台词'), beats[3][:40])
    check('B3e 台词逐字搬运（一个字都不许改）', '我进来了。' in beats[3], beats[3][:60])
    check('B3f 说话人换成人名', beats[3].startswith('P02｜场次S02｜老周（对白）'), beats[3][:30])
    check('B3g 剧本平文里带语气', any('老周（低沉）：我进来了。' == l for l in script), str(script))
    check('B3h 内容里的竖线被换成斜线（否则四段解析被破）',
          '|' not in beats[2] and '推开/木门' in beats[2] and beats[2].count('｜') == 3,
          beats[2][:40])
    check('B3i safe_cell 直接测：`a|b｜c` → `a/b/c`', SJ.safe_cell('a|b｜c') == 'a/b/c', SJ.safe_cell('a|b｜c'))

    outd = os.path.join(tmp, 'out')
    code = subprocess.call([sys.executable, os.path.join(HERE, 'script_json_to_liqi.py'), sj,
                            '--cast', cast, '--out', outd], stdout=subprocess.DEVNULL)
    check('B3j CLI 每集产出 beats + script 两份', code == 0
          and os.path.exists(os.path.join(outd, '测试剧-E01-beats.txt'))
          and os.path.exists(os.path.join(outd, '测试剧-E01-script.txt')), 'exit=%d' % code)

    # 注入：没有 episodes → 必须 exit 2，不许产出空文件
    bad = os.path.join(tmp, 'bad.json')
    w(bad, '{"source": "x"}')
    code = subprocess.call([sys.executable, os.path.join(HERE, 'script_json_to_liqi.py'), bad],
                           stdout=subprocess.DEVNULL)
    check('B3k 缺 episodes → 退出码 2', code == 2, 'exit=%d' % code)
    code = subprocess.call([sys.executable, os.path.join(HERE, 'script_json_to_liqi.py'), sj, '--ep', '9'],
                           stdout=subprocess.DEVNULL)
    check('B3l --ep 越界 → 退出码 2（不是静默成功）', code == 2, 'exit=%d' % code)


CARD_SINGLE = '''## ① S01-C · 院门 · 场景图

─── 复制开始 ───
挂图：@IMG-S01C
输出：1920x1080
场景：北方院门，门框有旧漆
光源：暖橙油灯从左侧低位打入
氛围：静，风带起少量尘
Negative Prompt：可读文字、水印、字幕、多个门框
─── 复制结束 ───
'''

MULTI_HEAD = '''## ② S01-C · 院门 · 三阶多视角

─── 复制开始 ───
挂图：@IMG-S01C
输出：2048x2048
场景：北方院门
光源：暖橙油灯
氛围：静
画面排布：2×2 四格，左上正门 / 右上侧门 / 左下门钉 / 右下门槛
硬性不变量：同一门框比例、同一漆面反光方向
核心强制约束：四格同一空间，禁止换场地
禁止内容：多个门框、第二个院子
Negative Prompt：可读文字、水印
─── 复制结束 ───
'''


def part_scene_prompt(tmp):
    print('\n[4] check_scene_prompt.py —— 场景/资产图提示词')
    single = os.path.join(tmp, 'scene.md')
    w(single, CARD_SINGLE)
    errs, _, infos = CSP.check(r(single))
    check('B4a 单视图卡八项齐全 → 0 ERROR', errs == [], str(errs[:2]))
    check('B4b 卡片计数进 info（1 张、多视角 0 张）',
          infos and '共 1 张卡片' in infos[0], str(infos))

    multi = os.path.join(tmp, 'multi.md')
    w(multi, MULTI_HEAD)
    errs2, _, infos2 = CSP.check(r(multi))
    check('B4c 多视角卡十二项齐全 → 0 ERROR', errs2 == [], str(errs2[:2]))
    check('B4d 多视角卡被识别（不算成单视图）', '多视角/四视图 1 张' in (infos2[0] if infos2 else ''), str(infos2))

    # 注入：删掉 Negative Prompt → 必须红
    broken = os.path.join(tmp, 'broken.md')
    w(broken, '\n'.join(l for l in CARD_SINGLE.split('\n') if not l.startswith('Negative Prompt')))
    errs3, _, _ = CSP.check(r(broken))
    check('B4e 缺 Negative Prompt → 1 ERROR（注入必红）',
          len(errs3) == 1 and 'Negative Prompt' in errs3[0], str(errs3))

    # 注入：多视角缺「硬性不变量」→ 必须点名多视角
    nolock = os.path.join(tmp, 'multi_nolock.md')
    w(nolock, '\n'.join(l for l in MULTI_HEAD.split('\n') if not l.startswith('硬性不变量')))
    errs4, _, _ = CSP.check(r(nolock))
    check('B4f 多视角缺「硬性不变量」→ 报错并注明跨格会漂移',
          len(errs4) == 1 and '多视角' in errs4[0] and '硬性不变量' in errs4[0], str(errs4))

    # 注入：「同上」引用式 → 必须红
    quote = os.path.join(tmp, 'quote.md')
    w(quote, CARD_SINGLE.replace('场景：北方院门，门框有旧漆', '场景：同上'))
    errs5, _, _ = CSP.check(r(quote))
    check('B4g 引用式写法（同上）→ 1 ERROR', len(errs5) == 1 and '引用式' in errs5[0], str(errs5))

    # 注入：没有卡片节 → 明确报「不像场景提示词包」
    noCard = os.path.join(tmp, 'noc.md')
    w(noCard, '# 只是一篇散文\n\n没有卡片。\n')
    errs6, _, _ = CSP.check(r(noCard))
    check('B4h 没有卡片节 → 明确报错（不当作通过）',
          len(errs6) == 1 and '找不到任何卡片节' in errs6[0], str(errs6))

    code = subprocess.call([sys.executable, os.path.join(HERE, 'check_scene_prompt.py'), multi],
                           stdout=subprocess.DEVNULL)
    check('B4i CLI 合规文件退出码 0', code == 0, 'exit=%d' % code)
    code = subprocess.call([sys.executable, os.path.join(HERE, 'check_scene_prompt.py'), broken],
                           stdout=subprocess.DEVNULL)
    check('B4j CLI 违规文件退出码 1', code == 1, 'exit=%d' % code)


DEDUPE_DOC = '''【风格】ink-wash-2d

```text
2D animation style, everything flat.
illustrated storybook shading with no rendered volume.
```

围栏外这句「2D animation」是说明文字，不该被改。
'''

DEDUPE_DOC2 = '''# style_id: ink-wash-2d

```text
2D animation style again.
```
'''


def part_dedupe(tmp):
    print('\n[5] dedupe_style.py —— 按风格清污染词')
    seed = os.path.join(os.path.dirname(HERE), 'references', 'style-registry.seed.json')
    styles = DS.load_styles(seed)
    check('B5a 种子注册表可读（含 50 个风格）', len(styles) >= 40, '%d 个' % len(styles))

    sid, how = DS.infer_style(DEDUPE_DOC, styles)
    check('B5b 从 `【风格】<id>` 推断出风格（来源=文件声明）',
          sid == 'ink-wash-2d' and how == '文件声明', '%s/%s' % (sid, how))
    check('B5c 换个声明形态也能认（`# style_id:`）',
          DS.infer_style(DEDUPE_DOC2, styles)[0] == 'ink-wash-2d')
    check('B5d 未知 id → (None, None)（不许猜一个最像的）',
          DS.infer_style('【风格】不存在的风格\n', styles) == (None, None))

    regs, kind = DS.regions(DEDUPE_DOC)
    check('B5e 围栏正文被切成 1 段作用区间（不是全文）',
          kind == '围栏正文' and len(regs) == 1, '%s / %d 段' % (kind, len(regs)))
    inside = DEDUPE_DOC[regs[0][1]:regs[0][2]]
    check('B5f 围栏外的说明句不在作用区间内（否则会误改说明）',
          '2D animation' in inside and '说明文字' not in inside)

    f1 = os.path.join(tmp, 'doc1.md')
    w(f1, DEDUPE_DOC)
    code = subprocess.call([sys.executable, os.path.join(HERE, 'dedupe_style.py'), f1,
                            '--fix', '--registry', seed], stdout=subprocess.DEVNULL)
    t1 = r(f1)
    check('B5g --fix 真把围栏内词换掉（2D animation → picture）',
          code == 0 and 'picture style, everything flat.' in t1, 'exit=%d' % code)
    check('B5h 围栏外的同词原样保留（作用区间没切错）',
          '围栏外这句「2D animation」' in t1)
    check('B5i 默认留备份 .bak，且备份是改前原文',
          os.path.exists(f1 + '.bak') and '2D animation style, everything flat' in r(f1 + '.bak'))

    f2 = os.path.join(tmp, 'doc2.md')
    w(f2, DEDUPE_DOC2)
    code = subprocess.call([sys.executable, os.path.join(HERE, 'dedupe_style.py'), f2,
                            '--fix', '--no-backup', '--registry', seed], stdout=subprocess.DEVNULL)
    check('B5j --no-backup 不留 .bak', code == 0 and not os.path.exists(f2 + '.bak'), 'exit=%d' % code)

    # 注入：拿不到 style_id 必须 exit 2，不许「猜一个风格就开改」
    f3 = os.path.join(tmp, 'doc3.md')
    w(f3, '没有任何风格声明的正文。\n')
    code = subprocess.call([sys.executable, os.path.join(HERE, 'dedupe_style.py'), f3,
                            '--fix', '--registry', seed], stdout=subprocess.DEVNULL)
    check('B5k 无风格声明 → 退出码 2，文件一字未改',
          code == 2 and r(f3) == '没有任何风格声明的正文。\n', 'exit=%d' % code)

    # 注入：--style 给了注册表里没有的 id → exit 2
    code = subprocess.call([sys.executable, os.path.join(HERE, 'dedupe_style.py'), f3, '--fix',
                            '--style', 'no-such-style', '--registry', seed], stdout=subprocess.DEVNULL)
    check('B5l --style 不在注册表 → 退出码 2', code == 2, 'exit=%d' % code)

    # 注入：注册表不存在 → exit 2（不许悄悄退回内置词表）
    code = subprocess.call([sys.executable, os.path.join(HERE, 'dedupe_style.py'), f3, '--fix',
                            '--style', 'ink-wash-2d', '--registry', os.path.join(tmp, 'nope.json')],
                           stdout=subprocess.DEVNULL)
    check('B5m 指定的注册表不存在 → 退出码 2（不静默换词表）', code == 2, 'exit=%d' % code)


def main():
    global FAIL
    tmp = tempfile.mkdtemp(prefix='liqi_helpers_')
    keep = False
    try:
        part_board(tmp)
        part_h3(tmp)
        part_script_json(tmp)
        part_scene_prompt(tmp)
        part_dedupe(tmp)
    except Exception as e:  # 自测自己崩了也要说清楚，而不是静默 0
        keep = True
        FAIL += 1
        print('  ❌ 自测异常：%r（现场保留：%s）' % (e, tmp))
    finally:
        if not keep:
            shutil.rmtree(tmp, ignore_errors=True)

    print('\n解析器自测：%d 通过 / %d 败' % (PASS, FAIL))
    return 1 if FAIL else 0


if __name__ == '__main__':
    sys.exit(main())
