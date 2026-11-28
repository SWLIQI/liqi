#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
audit_utility.py —— 模型可执行性审计（v7.2.0）

用途：判「这段文字对视频模型有没有作用」，不判合规、不判文采。
输出三类：
  A 进不了模型（元数据 / 参数行混进正文）
  B 进得去但无收益（层名标签 / 抽象取舍 / 重复句 / 冗余 title）
  C 可能反向执行（负向点名 / 剪辑概念混入画面）

用法：
  python scripts/audit_utility.py <提示词包.md> [--detail] [--json]
  python scripts/audit_utility.py --self-test

退出码：0 = 无命中｜1 = 有建议项｜2 = 未执行（抽不到镜块）
纪律：未执行不是通过。
"""
import argparse
import io
import json
import re
import sys

BODY_START = re.compile(r"^镜\s*\d+\s*[｜|]")
BODY_END = re.compile(r"^——\s*以下不进正文|^##\s*附|^#\s*附")

# A 类：只在「正文区」里判（正文之外出现属正常）
RE_META = re.compile(r"^(【(?:赛道|三锁|模型版本|素材形态|资产依赖分级|集级预算|段缝声明|配额声明|节奏档位|渲染状态)】)")
RE_PARAM = re.compile(r"^#?\s*(#\s*)?(duration|ratio|输出规格|首帧来源|首帧绑定|景深注记|后期|title)\b|^#\s*(duration|ratio|title)")

# B 类
RE_SOUND_LABEL = re.compile(r"(环境层|动作层|呼吸层|逼近层)\s*：")
RE_BUDGET = re.compile(r"保真预算|预算：")
RE_BUDGET_ABSTRACT = re.compile(r"省\s*=\s*[^；\n]*?(只给|简略|虚化|轮廓|省略|虚掉)")
RE_TITLE_DUP = re.compile(r"^#\s*title\s*:", re.M)

# C 类
RE_NEG_NAME = re.compile(r"(不出现|不要出现|禁止出现)[^。；\n]{0,12}(第[二三四五六七八九十]+个|重影|分身|镜像|陌生人)")
RE_EDIT_TERM = re.compile(r"(叠化|闪回|插入镜|空镜过渡|转场点|剪辑点|跳切)")
RE_BEAT = re.compile(r"^【时间轴】([\d.]+)-([\d.]+)s：([^。]*)。")

CODES = {
    "W-MU-META-IN-BODY": ("A", "元数据混入正文（模型读不到，白占额度）"),
    "W-MU-PARAM-IN-BODY": ("A", "参数行混入正文（应由页面 / API 设置）"),
    "W-MU-SOUND-LABEL": ("B", "声音用了四层分工标签（2.5 面无电平字段，层名不是标记）"),
    "W-MU-BUDGET-ABSTRACT": ("B", "保真预算写成抽象取舍（模型没有预算概念）"),
    "W-MU-RESTATE": ("B", "同一句在包内复述≥4 次（应上提到包首）"),
    "W-MU-DUP-TITLE": ("B", "参数行 # title 与镜号标题重复"),
    "W-MU-NEG-NAME": ("C", "正文负向点名具体人物 / 缺陷（命名即种入）"),
    "W-MU-EDIT-TERM": ("C", "剪辑概念混进画面描述（模型会照着画）"),
    "W-MU-KIT-SPLIT": ("B", "相邻两拍四件套完全相同（合并成一拍，别给模型假切点）"),
}


def split_blocks(text):
    """按「镜 N｜」切块，返回 [(镜号行, 正文行列表)]。"""
    lines = text.split("\n")
    idx = [i for i, l in enumerate(lines) if BODY_START.match(l.strip())]
    if not idx:
        return []
    blocks = []
    for k, start in enumerate(idx):
        end = idx[k + 1] if k + 1 < len(idx) else len(lines)
        chunk = lines[start:end]
        body = []
        for l in chunk:
            if BODY_END.match(l.strip()):
                break
            body.append(l)
        blocks.append((chunk[0].strip(), body))
    return blocks


def verbatim_set(text):
    """压句与配色句是锚文件要求逐字复用的，不算复述冗余（v7.5.0）。"""
    out = set()
    m = re.search(r'〇\s*风格锚压句[^\n]*\n([\s\S]*?)(?=\n(?:#{1,6}\s|[-*]{3,}|镜\s*\d+|【|>)|$)', text)
    if m:
        for x in re.split(r'[。；\n]', m.group(1)):
            x = x.strip()
            if len(x) >= 12:
                out.add(x)
    for x in re.split(r'[。；\n]', text):
        x = x.strip()
        if x.startswith('配色：') and len(x) >= 8:
            out.add(x)
    return out


def sentence_restate(blocks, allow=frozenset()):
    """同一 ≥15 字句子在包内出现 ≥4 次（压句 / 配色句除外）。"""
    """同一 ≥15 字句子在包内出现 ≥4 次。"""
    counter = {}
    where = {}
    for title, body in blocks:
        for l in body:
            s = l.strip()
            if not s or s.startswith(("整体风格", "本镜光色基调", "Must not", "#")):
                continue
            for sent in re.split(r"[。；]", s):
                sent = sent.strip()
                if len(sent) < 15 or sent in allow:
                    continue
                counter[sent] = counter.get(sent, 0) + 1
                where.setdefault(sent, title)
    return [(s, n, where[s]) for s, n in counter.items() if n >= 4]


def kit_split(blocks):
    """相邻两拍：景别 / 机位 / 运镜 / 镜头 完全相同且时间首尾相接 → 本应是同一镜头。"""
    hits = []
    for title, body in blocks:
        prev = None
        for l in body:
            m = RE_BEAT.match(l.strip())
            if not m:
                continue
            st, en, kit = float(m.group(1)), float(m.group(2)), m.group(3)
            if prev and prev[0] == kit and abs(prev[1] - st) < 1e-6:
                hits.append((title, "%g-%gs 与 %g-%gs 同套（%s）" % (prev[2], prev[1], st, en, kit)))
            prev = (kit, en, st)
    return hits


def audit(text):
    hits = []
    blocks = split_blocks(text)
    if not blocks:
        return None, hits
    for title, body in blocks:
        for i, l in enumerate(body):
            s = l.strip()
            if not s:
                continue
            if RE_META.match(s):
                hits.append(("W-MU-META-IN-BODY", title, s))
            if RE_PARAM.match(s) and not s.startswith("——"):
                hits.append(("W-MU-PARAM-IN-BODY", title, s))
            if RE_SOUND_LABEL.search(s):
                hits.append(("W-MU-SOUND-LABEL", title, s))
            if RE_BUDGET.search(s) and RE_BUDGET_ABSTRACT.search(s):
                hits.append(("W-MU-BUDGET-ABSTRACT", title, s))
            if not s.startswith("Must not") and RE_NEG_NAME.search(s):
                hits.append(("W-MU-NEG-NAME", title, s))
            if RE_EDIT_TERM.search(s) and not s.startswith("声音"):
                hits.append(("W-MU-EDIT-TERM", title, s))
    for s, n, title in sentence_restate(blocks, verbatim_set(text)):
        hits.append(("W-MU-RESTATE", title, "%d 次：%s" % (n, s)))
    for t, s in kit_split(blocks):
        hits.append(("W-MU-KIT-SPLIT", t, s))
    for m in RE_TITLE_DUP.finditer(text):
        hits.append(("W-MU-DUP-TITLE", "-", m.group(0)))
    return blocks, hits


def self_test():
    """八条断言：注入坏输入必红，好输入必绿。"""
    ok_body = """镜1｜测（9s）
出场人物：甲——深灰外套
【事件脚本】
【时间轴】0-4s：中景 · 固定 · 标准镜头。甲推开门，门轴一声轻响。
本镜保真预算：主 = 门轴与门缝；次 = 甲的手
声音设计：<门轴一声>
对白：无

—— 以下不进正文 ——
# duration: 9s | # ratio: 16:9
"""
    bad = {
        "W-MU-META-IN-BODY": ok_body.replace("出场人物：甲——深灰外套", "【三锁】模型=2.5"),
        "W-MU-PARAM-IN-BODY": ok_body.replace("本镜保真预算", "# ratio: 16:9"),
        "W-MU-SOUND-LABEL": ok_body.replace("声音设计：<门轴一声>", "声音设计：环境层：底噪"),
        "W-MU-BUDGET-ABSTRACT": ok_body.replace("次 = 甲的手", "次 = 甲的手；省 = 背景只给轮廓"),
        "W-MU-NEG-NAME": ok_body.replace("甲推开门", "甲推开门，不出现第二个人"),
        "W-MU-EDIT-TERM": ok_body.replace("甲推开门，门轴一声轻响", "叠化到甲推开门"),
        "W-MU-DUP-TITLE": ok_body.replace("# duration", "# title: 镜1\n# duration"),
        "W-MU-KIT-SPLIT": ok_body.replace("【时间轴】0-4s：中景 · 固定 · 标准镜头。甲推开门，门轴一声轻响。",
                                          "【时间轴】0-3s：中景 · 固定 · 标准镜头。甲推开门。\n【时间轴】3-9s：中景 · 固定 · 标准镜头。门轴一声轻响。"),
    }
    fails = []
    blocks, hits = audit(ok_body)
    if not blocks:
        fails.append("好输入被判未执行")
    if hits:
        fails.append("好输入误报：%s" % [h[0] for h in hits])
    for code, sample in bad.items():
        _, h = audit(sample)
        if not any(x[0] == code for x in h):
            fails.append("注入 %s 未报红" % code)
    # 复述：同一句 ≥15 字出现 4 次
    rep = ok_body + ok_body.replace("镜1｜测（9s）", "镜2｜测（9s）") * 3
    _, h = audit(rep)
    if not any(x[0] == "W-MU-RESTATE" for x in h):
        fails.append("复述未报红")
    # 无镜块必须返回 None（未执行，不是通过）
    if audit("随便一段没有镜号的话")[0] is not None:
        fails.append("无镜块没有返回未执行")
    for f in fails:
        print("FAIL", f)
    total = 10
    print("模型可执行性审计自测：%d 通过 / %d 败" % (total - len(fails), len(fails)))
    return 0 if not fails else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path", nargs="?")
    ap.add_argument("--detail", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        sys.exit(self_test())
    if not a.path:
        print("用法：python scripts/audit_utility.py <包.md> [--detail] [--json]")
        sys.exit(2)
    text = io.open(a.path, encoding="utf-8").read()
    blocks, hits = audit(text)

    if a.json:
        print(json.dumps({"file": a.path, "blocks": len(blocks or []), "hits": [{"code": c, "镜": t, "原文": s} for c, t, s in hits]}, ensure_ascii=False, indent=2))
        sys.exit(0 if hits is not None else 2)

    line = "=" * 68
    print(line)
    print("模型可执行性审计（v7.2.0）：%s" % a.path)
    print(line)
    if blocks is None:
        print("❌ 抽不到任何镜块（认的是「镜 N｜标题（Ns）」段头）—— 本门这一次未实际执行，不能算通过。")
        sys.exit(2)
    print("镜块 %d ｜ 命中 %d 条（A 类 %d ／ B 类 %d ／ C 类 %d）"
          % (len(blocks), len(hits),
             sum(1 for h in hits if CODES[h[0]][0] == "A"),
             sum(1 for h in hits if CODES[h[0]][0] == "B"),
             sum(1 for h in hits if CODES[h[0]][0] == "C")))
    if hits:
        print()
        for code in sorted(CODES, key=lambda c: CODES[c][0] + c):
            got = [h for h in hits if h[0] == code]
            if not got:
                continue
            print("[%s 类] %s ×%d —— %s" % (CODES[code][0], code, len(got), CODES[code][1]))
            if a.detail:
                for _, t, s in got[:6]:
                    print("   · %s：%s" % (t, s[:80]))
            else:
                print("   · %s：%s" % (got[0][1], got[0][2][:60]))
    else:
        print("✅ 未命中：镜块正文里没有元数据、没有层名标签、没有抽象取舍、没有重复句。")
    print()
    print("提示：A 类不是「删」，是「别粘」；B 类删掉输出不变；C 类要改写不是删除。判据见 references/专项_模型可执行性审计.md。")
    sys.exit(0 if not hits else 1)


if __name__ == "__main__":
    main()
