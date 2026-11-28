# -*- coding: utf-8 -*-
"""check_handoff.py —— 三段式交接契约的机检（U21）＋ 缺失即降级协议（U20）。

用法：python scripts/check_handoff.py <handoff.json> [--json]
约束事实源：`references/交接_schema.json`（schema=liqi.handoff.v1）；
比例白名单事实源：`references/model-limits.json#ratio_whitelist`。
人读口径：`references/交接_三skill契约.md`。

为什么这段要用机器判：交接的两种沉默故障都不是「写错字」，而是**结构缺一块**——
① 下游缺席却没写降级（交付看起来跟全流程跑过一样）；② 回填的诊断挂在了改过 shot_id 的镜上。
散文交接拦不住这两种，结构化契约可以。

退出码：0 = 合格；2 = 有 ERROR（与全库其它门同口径）。
"""
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def read_json(p):
    with io.open(p, 'r', encoding='utf-8') as f:
        return json.load(f)


def resolve_root(p):
    p = os.path.abspath(p)
    return os.path.dirname(p) if os.path.basename(p).lower() == 'scripts' else p


def validate(doc, schema, limits):
    errs = []
    for k in schema.get('required', []):
        if k not in doc:
            errs.append('缺顶层字段「%s」' % k)
    if doc.get('schema') != schema.get('schema'):
        errs.append('schema 不符：期望 %s，实为 %r' % (schema.get('schema'), doc.get('schema')))
    if not str(doc.get('task_id') or '').strip():
        errs.append('task_id 为空 —— 交接必须绑一个任务，否则不知道这份诊断挂在哪次交付上')

    # surface
    sf, scfg = doc.get('surface') or {}, schema.get('surface') or {}
    for k in scfg.get('required', []):
        if k not in sf:
            errs.append('surface 缺「%s」' % k)
    if sf.get('model') not in scfg.get('model_enum', []):
        errs.append('surface.model=%r 不在枚举 %s' % (sf.get('model'), scfg.get('model_enum')))
    if sf.get('track') not in scfg.get('track_enum', []):
        errs.append('surface.track=%r 不在枚举 %s' % (sf.get('track'), scfg.get('track_enum')))
    # model-limits.json 里 ratio_whitelist 是**对象**（values / extra / h3_values + 口径说明），
    # 不是平铺数组——第一版按数组读，把整份说明当白名单比对，两份合格样例全被误杀。
    wl = (limits or {}).get('ratio_whitelist') or {}
    if isinstance(wl, dict):
        vals = list(wl.get('h3_values') if sf.get('model') == 'H3' else wl.get('values') or [])
        vals += list(wl.get('extra') or [])
    elif isinstance(wl, list):
        vals = list(wl)
    else:
        vals = []
    if vals and sf.get('ratio') not in vals:
        errs.append('surface.ratio=%r 不在 model-limits.json 白名单 %s'
                    % (sf.get('ratio'), vals))
    elif not vals:
        errs.append('读不到 model-limits.json 的 ratio_whitelist —— 白名单缺失时不许放行（无从核对）')

    # handoff 三段
    hd = doc.get('handoff') or {}
    hcfg = schema.get('handoff') or {}
    for k in hcfg.get('required', []):
        if k not in hd:
            errs.append('handoff 缺段「%s」—— 三段式缺一段，下游就少一环' % k)
    segs = hcfg.get('segments') or {}
    shots = doc.get('shots') or []
    dgrad_cfg = hcfg.get('degraded_when_unavailable') or {}

    for seg_name, cfg in segs.items():
        seg = hd.get(seg_name)
        if not isinstance(seg, dict):
            if seg_name in hcfg.get('required', []):
                continue
            continue
        for f in cfg.get('required_fields', []):
            if f not in seg:
                errs.append('handoff.%s 缺字段「%s」' % (seg_name, f))
        if cfg.get('skill') and seg.get('skill') and seg['skill'] != cfg['skill']:
            errs.append('handoff.%s.skill=%r 与契约 %s 不符（挂错来源比缺席更糟）'
                        % (seg_name, seg['skill'], cfg['skill']))
        if seg_name == 'skeleton_from':
            if seg.get('shots') != len(shots):
                errs.append('skeleton_from.shots=%r 与实际 shots %d 镜不符 —— 下游会以为少/多看镜'
                            % (seg.get('shots'), len(shots)))
            continue
        avail = seg.get('available')
        if avail is True:
            field = cfg.get('feeds_shot_field')
            empty = [s.get('shot_id') for s in shots if not str(s.get(field) or '').strip()]
            if empty:
                errs.append('%s 标了 available=true，但 %s 这些镜的「%s」是空的 —— 拿到了却没落，等于没拿'
                            % (seg_name, '、'.join(str(x) for x in empty[:5]), field))
        elif avail is False:
            dg = seg.get('degraded')
            if not isinstance(dg, dict):
                errs.append('%s 标了 available=false 但没写 degraded —— 缺席必须显式降级，不写就是假称跑过'
                            % seg_name)
            else:
                for f in dgrad_cfg.get('required', []):
                    if f not in dg or (f != 'recorded' and not str(dg.get(f) or '').strip()):
                        errs.append('%s.degraded 缺「%s」（reason/fallback 必填）' % (seg_name, f))
                if dgrad_cfg.get('recorded_must_be_true') and dg.get('recorded') is not True:
                    errs.append('%s.degraded.recorded 必须为 true —— 降级要记进交付说明，不靠记性'
                                % seg_name)
        else:
            errs.append('%s.available 必须是 true 或 false（实为 %r）' % (seg_name, avail))

    # shots
    s_cfg = schema.get('shots') or {}
    if len(shots) < (s_cfg.get('min_count') or 1):
        errs.append('shots 只有 %d 镜，少于下限 %d' % (len(shots), s_cfg.get('min_count') or 1))
    pat = re.compile(s_cfg.get('shot_id_pattern') or r'.')
    ids = []
    for i, s in enumerate(shots):
        for f in s_cfg.get('required', []):
            if f not in s or str(s.get(f) or '').strip() == '':
                errs.append('第 %d 镜缺「%s」' % (i + 1, f))
        sid = s.get('shot_id')
        if isinstance(sid, str):
            ids.append(sid)
            if not pat.match(sid):
                errs.append('第 %d 镜 shot_id=%r 不合格式（应如 S01P01 / S02P03b）' % (i + 1, sid))
        d = s.get('duration')
        neg1 = (s_cfg.get('duration') or {}).get('integer_or')
        if not isinstance(d, int) or isinstance(d, bool):
            errs.append('第 %d 镜 duration=%r 必须是整数秒' % (i + 1, d))
        elif d != neg1 and d < ((s_cfg.get('duration') or {}).get('min_positive') or 1):
            errs.append('第 %d 镜 duration=%d 非法（正整数秒或 %s=模型自选）' % (i + 1, d, neg1))
        mx = s_cfg.get('skeleton_max_chars')
        if isinstance(s.get('skeleton'), str) and mx and len(s['skeleton']) > mx:
            errs.append('第 %d 镜 skeleton %d 字符，超 %d —— 交接传的是骨架，不是整包重贴'
                        % (i + 1, len(s['skeleton']), mx))
    if s_cfg.get('shot_id_unique'):
        dups = sorted(set(x for x in ids if ids.count(x) > 1))
        if dups:
            errs.append('shot_id 重复：%s —— 下游诊断会分不清挂在哪一镜' % '、'.join(dups[:5]))
    return errs


def main(argv):
    args = [a for a in argv[1:] if not a.startswith('-')]
    root = resolve_root('.')
    # 无参时校验 canon 正例：run_all_checks 的步骤表要一条能直接跑的固定命令
    # （带路径参数会让 .ps1 / .sh 两个入口的命令串不一致，parity 当场红）。
    if not args:
        args = [os.path.join(root, 'fixtures', 'handoff_ok.json')]
        print('（未给文件，校验 canon 正例 fixtures/handoff_ok.json）')
    tgt = args[0]
    try:
        doc = read_json(tgt)
    except (IOError, OSError) as e:
        print('❌ 读不到 %s：%s' % (tgt, e))
        print('\n合计：1 ERROR —— 输入都没读到，这门等于没跑')
        return 2
    except ValueError as e:
        print('❌ %s 不是合法 JSON：%s' % (tgt, e))
        print('\n合计：1 ERROR')
        return 2

    try:
        schema = read_json(os.path.join(root, 'references', '交接_schema.json'))
    except (IOError, OSError, ValueError) as e:
        print('❌ 读不到契约 schema：%s（门没有事实源，等于没跑）' % e)
        return 2
    try:
        limits = read_json(os.path.join(root, 'references', 'model-limits.json'))
    except (IOError, OSError, ValueError):
        limits = {}

    errs = validate(doc, schema, limits)
    n_shots = len(doc.get('shots') or [])
    if '--json' in argv:
        print(json.dumps({'ok': not errs, 'errors': errs, 'shots': n_shots}, ensure_ascii=False, indent=2))
        return 0 if not errs else 2
    print('交接契约校验：%s（%d 镜）' % (os.path.basename(tgt), n_shots))
    for e in errs:
        print('  ❌ %s' % e)
    if errs:
        print('\n合计：%d ERROR / 0 WARN —— 契约不合格，不许交接' % len(errs))
        return 2
    print('\n合计：0 ERROR / 0 WARN —— 三段齐、降级有记录、镜号与回填对得上')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
