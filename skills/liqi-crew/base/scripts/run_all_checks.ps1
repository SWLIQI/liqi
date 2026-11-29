#!/usr/bin/env pwsh
# -*- coding: utf-8 -*-
# liqi 一键自检 · Windows 原生入口（v6.20.1 · Wave 0 补齐）
#
# 为什么要有这个文件：`run_all_checks.sh` 是本技能唯一的基线入口，但它是 bash 脚本。
# Windows 上没有 bash、没有 WSL 的机器（2026-11-25 实测的那台就是）根本跑不了它——
# 于是「17 套自测全绿 + 三份样例同基线」这句结论，在 Windows 上**从来没有被机器证明过**，
# 只能靠人一条条敲。这正是 6.20.0 的病根之一：门禁存在，入口缺一条腿。
#
# 本脚本不是另起一套口径，而是 .sh 的逐条移植：同样的环境医生预检、同样的 23 步、
# 同样的「末行 0 败 + 用例数 ≥ 1」判定、同样的样例基线表、同样的退出码 0/1/2。
#
# **防漂移**：启动时先解析 `run_all_checks.sh` 里的 add_step 表，与下面 $STEPS 的
# 名称/命令逐条比对，不一致就当场报 ❌ 并 exit 2。两个入口的步骤表因此不可能悄悄分家
# ——「同一个数字写两处、靠人记得同步」是这套技能反复栽的坑，这里用机检堵住。
#
# 用法：
#   pwsh scripts/run_all_checks.ps1            # 21 套自测
#   pwsh scripts/run_all_checks.ps1 --full     # 另跑三份官方样例，与基线数字比对
#   pwsh scripts/run_all_checks.ps1 --list     # 只列步骤，不执行
# 环境变量：
#   $env:NODE=... / $env:PY=...   指定解释器（默认依次探测）
# 退出码：0 全过；1 有失败或样例数字漂移；2 用法错误 / 运行时缺失 / 不在技能包根目录 / 两入口表不一致

$ErrorActionPreference = 'Continue'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$HERE = Split-Path -Parent $MyInvocation.MyCommand.Path
$ROOT = Split-Path -Parent $HERE
Set-Location $HERE

if (-not (Test-Path (Join-Path $ROOT 'SKILL.md'))) {
    Write-Host "❌ 不在技能包根目录（找不到 $ROOT\SKILL.md）"
    exit 2
}

$FULL = $false; $LIST = $false
$CopyArgs = @()
if ($env:LIQI_PACKAGE_CHECK -eq '1') { $CopyArgs = @('--package') }
foreach ($a in $args) {
    switch ($a) {
        '--full' { $FULL = $true }
        '--list' { $LIST = $true }
        '-h' { $LIST = $true }
        '--help' { $LIST = $true }
        default { Write-Host "❌ 未知参数：$a（可用：--full / --list / --help）"; exit 2 }
    }
}

# ── 运行时探测 ──────────────────────────────────────────────────────────────
function Find-Exe([string[]]$cands) {
    foreach ($c in $cands) {
        $cmd = Get-Command $c -ErrorAction SilentlyContinue
        if ($cmd) { return $cmd.Source }
    }
    return $null
}
$NODE = if ($env:NODE) { $env:NODE } else { Find-Exe @('node', 'nodejs') }
$PY = if ($env:PY) { $env:PY } else { Find-Exe @('python3', 'python', 'py') }

# Windows 的 Python 默认控制台编码不是 UTF-8，含中文/emoji 的子进程输出会变问号并打断
# 自测里的字符串断言（2026-10-24 实测）。.sh 里也是这条，必须同一个口径。
$env:PYTHONUTF8 = '1'
$env:LIQI_ORIGIN = 'selftest'

$GRN = "`e[32m"; $RED = "`e[31m"; $YEL = "`e[33m"; $DIM = "`e[90m"; $RST = "`e[0m"
if ($env:NO_COLOR) { $GRN = ''; $RED = ''; $YEL = ''; $DIM = ''; $RST = '' }

# ── 步骤表（与 run_all_checks.sh 的 add_step 表逐条对齐）────────────────────
$STEPS = @(
    @{ Name = 'check_prompt 单包判据自测';      Note = '投喂块语法 / 全部规则码 / 五种段骨架 / 锁①型号';                        Exe = 'node'; Argv = @('selftest_check_prompt.mjs') }
    @{ Name = 'check_prompt_h3 base 与 Ref2VA 分流'; Note = 'H3 三字段 vs 六段式 / # mode: / h3max 下限';                    Exe = 'node'; Argv = @('selftest_check_prompt_h3.mjs') }
    @{ Name = 'check_style 风格锚一致性';       Note = '风格路由 / 负面词自洽 / 出图面识别';                                  Exe = 'node'; Argv = @('selftest_check_style.mjs') }
    @{ Name = 'gates_stats 判读结论';           Note = '未查分类合计 / 停滞·收敛·恶化判定 / 未查不进 Top 榜';                  Exe = 'node'; Argv = @('selftest_gates_stats.mjs') }
    @{ Name = '环境医生自测';                   Note = 'python 探测与红黄分级 / 假名注入必红 / ffmpeg 缺席降黄 / CLI --json 纯度（C17）'; Exe = 'node'; Argv = @('selftest_check_env.mjs') }
    @{ Name = '边界与跨机同判（JS ↔ Python）';  Note = '长段三条件 / 15% 容差 / 2.0 面 20s 双机同判';                          Exe = 'py';   Argv = @('selftest_boundary.py') }
    @{ Name = '契约核销器自测';                 Note = '契约格式 / 核销状态机';                                              Exe = 'py';   Argv = @('audit_contract.py', '--self-test') }
    @{ Name = 'audit_risk 过审预检自测';        Note = '正文边界（围栏 / 说明行 / 表格 / 禁令）/ 风险分档位 / 假绿防线';        Exe = 'py';   Argv = @('selftest_audit_risk.py') }
    @{ Name = 'audit_literal 抽象表述自测';     Note = '13 类各一正例 / 正文排除七分支 / 误报表 / 附文止扫 / 假绿三路';            Exe = 'py';   Argv = @('selftest_audit_literal.py') }
    @{ Name = 'audit_render 渲染后机检自测';    Note = '假绿防线三路 / 黑帧 / 冻帧 / 静音 / 画幅 / 时长对账 / --json 纯度';        Exe = 'py';   Argv = @('selftest_audit_render.py'); Optional = 'ffmpeg' }
    @{ Name = '渲染台账自测';                   Note = 'add 落盘与四码 / harness_error 不进 scored / 重 roll 超 3 停对账（C18）';      Exe = 'py';   Argv = @('selftest_render_ledger.py') }
    @{ Name = '教训库聚合自测';                 Note = '双台账罗列与高频返工分组 / --top 截断 / 坏行跳过 / 空树与缺参（C24）';        Exe = 'py';   Argv = @('selftest_lessons_aggregate.py') }
    @{ Name = '连续性锁对账自测';               Note = '锁面逐字 / 负面区命中不算 / 解锁跳过 / 镜号范围无交集（C28）';              Exe = 'py';   Argv = @('selftest_audit_continuity_lock.py') }
    @{ Name = 'liqi.json 项目配置自测';         Note = '未知键 / 类型 / 相对路径按配置目录 / 显式 CLI 优先 / --json 纯度';          Exe = 'py';   Argv = @('selftest_config.py') }
    @{ Name = 'audit_all 总账末段与 --config';  Note = '行内未查必须出现且与行内数字一致 / 默认退出码不受影响 / --strict';          Exe = 'py';   Argv = @('selftest_audit_all.py') }
    @{ Name = '退出码五态回归';                 Note = '0 全清 / 1 阻断 / 2 配置面 / 3 仅 warning / 4 有未查（优先级 E > 未查 > warning）'; Exe = 'py';   Argv = @('selftest_exit_codes.py') }
    @{ Name = '冲突模式扫描器自测';             Note = 'K1 围栏 / K5 跳出口径 / K7 组数 / K8 skip 类别（含豁免与去重）';            Exe = 'py';   Argv = @('selftest_scan_conflicts.py') }
    @{ Name = '参考库可达性自测';               Note = '孤儿文档 / 断链 / 干净对照 / 他人路径与占位符不误报';                      Exe = 'py';   Argv = @('selftest_refs_reachable.py') }
    @{ Name = '参考库可达性';                   Note = '从 SKILL.md 出发做闭包：references 每份都走得到 / 沿路无断链';              Exe = 'py';   Argv = @('check_refs_reachable.py') }
    @{ Name = '规则总表自测';                   Note = '干净必绿 / 脚本新增码必红 / 表多码必红 / 表缺失必红 / 人工说明保留';        Exe = 'py';   Argv = @('selftest_rule_table.py') }
    @{ Name = '规则总表一致性';                 Note = '脚本字面量 ↔ references/00_规则总表.md 双向对照（不多一个码，不少一个码）'; Exe = 'py';   Argv = @('check_rule_table.py') }
    # G3（v6.25.0）：全库其它门只跑 4 个官方样例，样例全绿只能证明「这几个包过」，
    # 证明不了「判据坏了会不会被发现」。反例是判据的反向证明：坏包必须红，且必须红在期望码上。
    @{ Name = 'G3 fixtures 硬断言';             Note = '好包必绿 / 坏包必红且红在期望码上（6 例 · 10 断言）';                    Exe = 'py';   Argv = @('check_fixtures.py', '..') }
    @{ Name = 'G3 fixtures 自证';               Note = '正例被改错必红 / 期望码不存在必红 / 坏包变绿必被抓 / 漏点名必红 / 清单缺失必红'; Exe = 'py';   Argv = @('selftest_fixtures.py') }
    @{ Name = 'G4 交接契约（三段式）';          Note = '三段齐 / 缺席必写降级三件套 / 回填不得空 / 镜号唯一 / 画幅按面白名单'; Exe = 'py';   Argv = @('check_handoff.py') }
    @{ Name = 'G4 交接契约自证';                Note = '降级缺失 / 回填缺失 / 镜号重复 / 面参数 / 镜数声明 / 非法 JSON（11 组）'; Exe = 'py';   Argv = @('selftest_handoff.py') }
    @{ Name = 'G4 发布台账与分片';              Note = '四要件齐全 / 日期对得上 CHANGELOG / 分片索引双向 / 版本无重不漏'; Exe = 'py';   Argv = @('check_release.py', '..') }
    @{ Name = 'G4 发布台账自证';                Note = '首条版本不符 / 四要件空 / 超预算 / 幽灵分片 / 版本重复 / 区间说谎（9 组）'; Exe = 'py';   Argv = @('selftest_release.py') }
    @{ Name = 'G4 三模型面矩阵';                Note = '面识别一致 / 记录数字与实测一致 / 不适用必有理由 / 无样例面有覆盖来源'; Exe = 'py';   Argv = @('matrix_gate.py', '--verify') }
    @{ Name = 'G4 矩阵自证';                    Note = '篡改数字 / 面漂移 / 空格免检 / 缺错面反证 / 漏样例（8 组）'; Exe = 'py';   Argv = @('selftest_matrix.py') }
    @{ Name = '技能包一致性';                   Note = '路径存在 / 码表两向一致 / 版本同步 / L1~L6 联动 / 数值源自洽';              Exe = 'node'; Argv = @('check_skill.mjs', '..') }
    @{ Name = '三副本同步';                     Note = 'scripts/references 逐字节一致 / 底座版本一致';                            Exe = 'py';   Argv = @('check_copies.py') + $CopyArgs }
    @{ Name = '同步链自证';                     Note = 'examples 根下 / fixtures 递归 / docs+release / 自有 CHANGELOG 条目 / dry-run / prune / 失败不半写（19 组）'; Exe = 'py'; Argv = @('selftest_sync_chain.py') }
    @{ Name = '解析器自证';                     Note = '看板段/镜/资产列序 / H3 逐镜时间码 / 节拍说话人 / 卡片切分 / 风格词表作用区间（60 组）'; Exe = 'py'; Argv = @('selftest_helpers.py') }
    @{ Name = '依赖型与门负向自证';             Note = '缺依赖明确失败 / check_skill 注入违规必红 / 统计器坏行计数（52 组）'; Exe = 'py'; Argv = @('selftest_dependent.py') }
    @{ Name = '模型可执行性审计自证';           Note = '10 条断言 / 八类注入必红 / 复述≥4 次 / 同机位连拍 / 无镜块=未执行（不是通过）'; Exe = 'py';   Argv = @('audit_utility.py', '--self-test') }
)
$TOTAL = $STEPS.Count

# ── 防漂移：与 .sh 的步骤表逐条比对 ─────────────────────────────────────────
function Assert-ParityWithSh {
    $shPath = Join-Path $HERE 'run_all_checks.sh'
    if (-not (Test-Path $shPath)) { return $true }   # 只装 Windows 侧副本时跳过
    $rows = Select-String -LiteralPath $shPath -Pattern '^\s*add_step\s+"([^"]+)"\s+"([^"]+)"\s+"([^"]+)"'
    if (-not $rows) { Write-Host "❌ 解析 run_all_checks.sh 的 add_step 表失败（一条都没读到）"; return $false }
    if ($rows.Count -ne $TOTAL) {
        Write-Host "❌ 两入口步骤数不一致：.sh $($rows.Count) 步 / .ps1 $TOTAL 步"
        return $false
    }
    $bad = @()
    for ($i = 0; $i -lt $TOTAL; $i++) {
        $m = $rows[$i].Matches[0]
        $shName = $m.Groups[1].Value; $shCmd = $m.Groups[3].Value
        $me = $STEPS[$i]
        # .sh 写的是 "$NODE selftest_x.mjs"，统一成 node/python + 参数序列再比
        # ${COPY_ARGS[*]} / ${COPY_ARGS[@]} 是空数组占位（普通模式展开为空、包体检模式才带 --package），
        # 静态比对时按空值处理，不能让占位符本身成为一个 argv token。
        # 同理 ps1 侧条件追加的 --package 也是同一条件参数，比对时一并剔除，两边都按结构比。
        $shClean = $shCmd -replace '\$NODE', 'node' -replace '\$PY', 'py' -replace '\$\{COPY_ARGS\[\*\]\}', '' -replace '\$\{COPY_ARGS\[@\]\}', ''
        $shCmdNorm = ($shClean -replace '\s+', ' ').Trim()
        $myArgv = ($me.Argv | Where-Object { $_ -ne '--package' }) -join ' '
        $myCmdNorm = ($me.Exe + ' ' + $myArgv.Trim()).Trim()
        if ($shName -ne $me.Name -or $shCmdNorm -ne $myCmdNorm) {
            $bad += ("  第 {0} 步：.sh「{1}」/ 「{2}」　↔　.ps1「{3}」/ 「{4}」" -f ($i + 1), $shName, $shCmdNorm, $me.Name, $myCmdNorm)
        }
    }
    if ($bad) {
        Write-Host "❌ 两个入口的步骤表已经分家（改一处忘改另一处）："
        $bad | ForEach-Object { Write-Host $_ }
        return $false
    }
    return $true
}

if (-not $LIST) {
    if (-not (Assert-ParityWithSh)) { exit 2 }
}

if ($LIST) {
    Write-Host "liqi 一键自检（Windows 入口）· 共 $TOTAL 步"
    for ($i = 0; $i -lt $TOTAL; $i++) {
        $s = $STEPS[$i]
        Write-Host ("  {0}. {1} —— {2}" -f ($i + 1), $s.Name, $s.Note)
        Write-Host ("      {0}{1}{2}" -f $DIM, ($s.Exe + ' ' + ($s.Argv -join ' ')), $RST)
    }
    if ($FULL) { Write-Host "  另：--full 会跑三份官方样例并与基线数字比对" }
    exit 0
}

echo ""
Write-Host "liqi 一键自检 —— $ROOT"
Write-Host "  node: $(if ($NODE) { $NODE } else { '（未找到）' })"
Write-Host "  python: $(if ($PY) { $PY } else { '（未找到）' })"
if (-not $NODE -or -not $PY) {
    Write-Host "❌ 运行时缺失：本套判据是双语言实现（JS 判据 + Python 审计），两边都要在。"
    if (-not $PY) { Write-Host "   补 Python：winget install Python.Python.3（或 Microsoft Store 搜 Python）" }
    if (-not $NODE) { Write-Host "   补 Node：winget install OpenJS.NodeJS.LTS" }
    exit 2
}

# ── 第 0 步·环境医生预检 ────────────────────────────────────────────────────
$envOut = & $NODE 'check_env.mjs' $ROOT 2>&1
$envRc = $LASTEXITCODE
$envOut | ForEach-Object { "  $_" }
if ($envRc -eq 1) {
    Write-Host "❌ 环境医生报红项（见上）——先按提示修复；黄项不影响除渲染机检外的其余门。"
    exit 2
}
echo ""

# ── 逐步执行 ────────────────────────────────────────────────────────────────
$pass_n = 0; $fail_n = 0; $lim_n = 0; $FAILED = @(); $LIMITED = @()
# 环境医生已经把 ffmpeg/ffprobe 判成黄项（黄不拦）。步骤表里 Optional='ffmpeg' 的那一步
# 因此只能执行前半段——**这不等于判据坏了**。口径：标「受限」并单列，既不许说成全绿
# （跳过不是通过），也不许把缺工具当成红项去修判据（那是查错方向）。
$noFfmpeg = ($envOut | Out-String) -match 'ffmpeg：(不在 PATH|缺席|未找到)'

for ($i = 0; $i -lt $TOTAL; $i++) {
    $s = $STEPS[$i]
    $exe = if ($s.Exe -eq 'node') { $NODE } else { $PY }
    $out = & $exe @($s.Argv) 2>&1
    $rc = $LASTEXITCODE
    $outText = ($out | Out-String)
    $lines = @($out | Where-Object { "$_".Trim() -ne '' } | ForEach-Object { "$_".TrimEnd("`r") })
    $last = ($lines | Where-Object { "$_" -match '结果：|合计：|PASSED|\d+ 通过 / \d+ 败' } | Select-Object -Last 1)
    if (-not $last) { $last = ($lines | Select-Object -Last 1) }

    # 受限：该步声明了 Optional 工具、本机缺这个工具、且脚本自己在末行说「跳过」
    $isLimited = ($s.Optional -eq 'ffmpeg') -and $noFfmpeg -and ($outText -match '跳过（无 ffmpeg）')

    $ok = $true; $why = ''
    if ($rc -ne 0) {
        $ok = $false; $why = "退出码 $rc"
    } elseif ("$last" -match '0 ERROR / 0 WARN') {
        # check_skill 口径：0E/0W 即过
    } elseif ("$last" -match 'PASSED') {
        if ("$last" -notmatch '（(\d+) 组）') { $ok = $false; $why = "PASSED 里读不出组数：$last" }
    } elseif ("$last" -notmatch '0 败') {
        $ok = $false; $why = "末行不是「0 败」：$(if ($last) { $last } else { '（无输出）' })"
    } else {
        if ("$last" -match '结果：(\d+) 过') {
            if ([int]$Matches[1] -lt 1) { $ok = $false; $why = '用例数 0 —— 脚本没注册用例，这不是通过' }
        } elseif ("$last" -match '(\d+) 通过') {
            if ([int]$Matches[1] -lt 1) { $ok = $false; $why = '用例数 0 —— 脚本没注册用例，这不是通过' }
        }
    }

    Write-Host -NoNewline ("[{0}/{1}] {2} " -f ($i + 1), $TOTAL, $s.Name)
    if ($isLimited -and -not $ok) {
        $lim_n++
        $LIMITED += "$($s.Name)（缺 $($s.Optional)：只跑了前半段）"
        Write-Host "${YEL}⚠️  受限执行（缺 ffmpeg，未计入通过）$RST"
        $lines | Select-Object -Last 4 | ForEach-Object { Write-Host "      $_" }
    } elseif ($ok) {
        $pass_n++
        Write-Host "$GRN✅ $(if ($last) { $last } else { '通过' })$RST"
    } else {
        $fail_n++
        $FAILED += "$($s.Name)：$why"
        Write-Host "$RED❌ $why$RST"
        $lines | Select-Object -Last 12 | ForEach-Object { Write-Host "      $_" }
        # 缺 ffmpeg 导致的「只跑了 R1~R3」不是脚本坏了，是这套用例在本机只执行了前三条。
        # 若这一套没被标成 Optional，就要在这里说清原因，否则看报告的人会去查判据。
        if ($outText -match '跳过（无 ffmpeg）') {
            Write-Host "      ${YEL}↑ 本机未装 ffmpeg/ffprobe，这套只执行了前半段；装好后重跑才算过（跳过不是通过）${RST}"
        }
    }
}

# ── 样例回归（--full）──────────────────────────────────────────────────────
$EX_FAIL = 0
function Check-Example {
    param([string]$Path, [int]$Cpe, [int]$Cpw, [int]$Ape, [int]$Apw, [int]$Apk, [string]$Apd)
    $full = Join-Path $ROOT $Path
    $cpRaw = & $NODE 'check_prompt.mjs' $full '--no-log' 2>&1
    $apRaw = & $PY 'audit_project.py' $full '--no-log' 2>&1
    $cp = ($cpRaw | Where-Object { "$_" -match '^结果：' } | Select-Object -Last 1)
    $ap = ($apRaw | Where-Object { "$_" -match '^结果：' } | Select-Object -Last 1)

    $gotCpe = if ("$cp" -match '结果：(\d+) error') { [int]$Matches[1] } else { $null }
    $gotCpw = if ("$cp" -match '/\s*(\d+) warning') { [int]$Matches[1] } else { $null }
    $gotApe = if ("$ap" -match '结果：(\d+) error') { [int]$Matches[1] } else { $null }
    $gotApw = if ("$ap" -match '/\s*(\d+) warning') { [int]$Matches[1] } else { $null }
    $gotApk = if ("$ap" -match '/\s*(\d+) 未查') { [int]$Matches[1] } else { 0 }
    $gotApd = if ("$ap" -match '未查（([^）]*)') { ($Matches[1] -split '，')[0] } else { '' }

    $tag = $Path -replace '^examples/', '' -replace '/包.md$', ''
    $got = "check_prompt $gotCpe`E/$gotCpw`W ｜ audit_project $gotApe`E/$gotApw`W/$gotApk`未查（$gotApd）"
    $mark = ($gotCpe -eq $Cpe) -and ($gotCpw -eq $Cpw) -and ($gotApe -eq $Ape) -and ($gotApw -eq $Apw) -and ($gotApk -eq $Apk) -and ($gotApd -eq $Apd)
    if ($mark) {
        Write-Host "  $GRN✅$RST $tag —— $got"
    } else {
        $script:EX_FAIL++
        Write-Host "  $RED❌$RST $tag —— $got　$DIM（基线 $Cpe`E/$Cpw`W ｜ $Ape`E/$Apw`W/$Apk`未查（$Apd））$RST"
    }
}

if ($FULL) {
    echo ""
    Write-Host "样例回归（基线 = v6.20.1 实测。v6.20.1 已修：A2 镜7 第二段去掉「摇臂」，场景名统一为注册表 display_name，"
    Write-Host "C3 未查消息补上「缺输入」标签；三行「未查」总数因此各 +1——C3 那道门一直在，只是此前没被归类）"
    Check-Example 'examples/黄金样例_A2_夜巡/包.md'  0 6 0 0 11 '缺输入 11'
    Check-Example 'examples/实战_梦中人_场1/包.md'  0 6 0 0 11 '缺输入 11'
    Check-Example 'examples/黄金样例_E01S02/包.md'  0 5 0 2 12 '缺输入 1 / 缺产物 10 / 门槛 1'

    # --auto 覆盖满格必须锁住：裸调用只给 10 未查，18/18 是自动发现输入后才有
    $autoRaw = & $PY 'audit_project.py' (Join-Path $ROOT 'examples\黄金样例_A2_夜巡\包.md') '--auto' '--no-log' 2>&1
    $autoRes = ($autoRaw | Where-Object { "$_" -match '^结果：' } | Select-Object -Last 1)
    $covLine = ($autoRaw | Where-Object { "$_" -match '覆盖\s+\d+\s+/\s+\d+' } | Select-Object -First 1)
    $covA = $null; $covB = $null
    if ("$covLine" -match '覆盖\s+(\d+)\s+/\s+(\d+)') { $covA = [int]$Matches[1]; $covB = [int]$Matches[2] }
    # 注意：$Matches 一被后续 -match 覆盖就丢，所以先取数再判定
    $covOk = ($null -ne $covA) -and ($covA -eq $covB)
    if ($covOk -and ("$autoRes" -match '0 error / 0 warning')) {
        Write-Host "  $GRN✅$RST 黄金样例_A2_夜巡（--auto）—— 覆盖 $covA / $covB ｜ $autoRes"
    } else {
        $EX_FAIL++
        Write-Host "  $RED❌$RST 黄金样例_A2_夜巡（--auto）—— 覆盖[$covA / $covB] ｜ $autoRes（期望覆盖满格且 0E/0W）"
    }

    # ── 四份官方样例：总账阻断必须为 0 ──────────────────────────────────────
    # 「按样例类型不适用」是门自己给出的结论（不适用 ≠ 通过），但它不该再算阻断。
    # 这条断言锁的是：无论靠类型判定还是靠真修，四份样例的总账阻断数都必须是 0。
    # 6.20.0 时这里是 4/4 全红而自测全绿——「样例即契约」当时并不成立。
    foreach ($tag in @('黄金样例_A2_夜巡', '实战_梦中人_场1', '黄金样例_E01S02', '实战_圆桌2x0_EP01')) {
        $pkg = Join-Path $ROOT ("examples\$tag\包.md")
        if (-not (Test-Path $pkg)) {
            $EX_FAIL++
            Write-Host "  $RED❌$RST $tag —— 样例不存在"
            continue
        }
        $raw = & $PY 'audit_all.py' $pkg '--no-log' 2>&1
        $line = ($raw | Where-Object { "$_" -match '阻断 (\d+)' } | Select-Object -Last 1)
        $bad = if ("$line" -match '阻断 (\d+)') { [int]$Matches[1] } else { -1 }
        $naM = if ("$line" -match '按样例类型不适用 (\d+)') { $Matches[1] } else { '0' }
        if ($bad -ne 0) {
            $EX_FAIL++
            Write-Host "  $RED❌$RST $tag（总账）—— 阻断 $bad（必须为 0；要么修，要么由包声明【样例类型】）"
        } else {
            Write-Host "  $GRN✅$RST $tag（总账）—— 阻断 0$(if ($naM -ne '0') { " ｜ 按类型不适用 $naM 门（不适用 ≠ 通过）" })"
        }
    }

    # ── 预期态清单（examples\expected.json）──────────────────────────────────
    # 6.20.0 的教训：把「1 error」写进基线（A2 那行 `1 6`），等于把缺陷固化成契约——
    # 谁修好谁报漂移。但反过来「把所有红都当缺陷」也不成立：E01S02 与圆桌的红，
    # 人家文档里写明了是设计如此。两头都不对的解法只有一个：
    # **把豁免写成数据，并且每条豁免必须带理由、责任、到期日。**
    #   · 实际比预期好 → 红（「已经修好了，把这条删掉」，否则白名单就是新的橡皮章）
    #   · 实际比预期差 → 红
    #   · 到期日已过 → 红（豁免不是永久居留权）
    $expPath = Join-Path $ROOT 'examples\expected.json'
    if (Test-Path $expPath) {
        $exp = Get-Content -LiteralPath $expPath -Raw -Encoding utf8 | ConvertFrom-Json
        $today = Get-Date
        foreach ($p in $exp.样例.PSObject.Properties) {
            $tag = $p.Name
            $e = $p.Value
            $pkg = Join-Path $ROOT ("examples\$tag\包.md")
            if (-not (Test-Path $pkg)) {
                $EX_FAIL++
                Write-Host "  $RED❌$RST 预期态清单里有不存在的样例：$tag"
                continue
            }
            $raw = & $PY 'audit_all.py' $pkg '--no-log' 2>&1
            $blockLine = ($raw | Where-Object { "$_" -match '阻断 (\d+)' } | Select-Object -Last 1)
            $got = if ("$blockLine" -match '阻断 (\d+)') { [int]$Matches[1] } else { -1 }
            $expN = [int]$e.阻断
            $expired = $false
            try { $expired = ([datetime]$e.到期) -lt $today } catch { $expired = $true }
            $why = ''
            if ("$e.理由" -notmatch '\S') { $why = '豁免没写理由' }
            elseif ($expired) { $why = "豁免已过期（到期 $($e.到期)）" }
            elseif ($got -gt $expN) { $why = "比预期更糟：实测阻断 $got ／ 预期 $expN" }
            elseif ($got -lt $expN) { $why = "已经好转：实测阻断 $got ／ 预期 $expN —— 请把这条从清单删掉（留着的白名单就是新的橡皮章）" }
            if ($why) {
                $EX_FAIL++
                Write-Host "  $RED❌$RST $tag（预期态）—— $why"
            } else {
                Write-Host "  ${YEL}⚠️ $RST $tag（预期态）—— 阻断 $got，与清单一致｜$($e.责任)｜到期 $($e.到期)"
            }
        }
    }
}

# ── 总账 ────────────────────────────────────────────────────────────────────
echo ""
Write-Host "────────────────────────────────────────────────────────────"
if ($fail_n -eq 0 -and $EX_FAIL -eq 0) {
    if ($lim_n -eq 0) {
        Write-Host "$GRN自测：$pass_n / $TOTAL 全过$RST"
        if ($FULL) { Write-Host "${GRN}样例：3 / 3 同基线${RST}" }
        Write-Host "$DIM注意：自测全绿只说明判据没被改坏，不说明门禁有用——覆盖不到的写法照样静默放行。$RST"
    } else {
        # 有受限步骤就不能说「全过」，但也不判红：缺 ffmpeg 是环境黄项，不是判据故障。
        # 一句话同时说清三件事：过了几步、哪一步没跑完、怎么补。
        Write-Host "${YEL}自测：$pass_n / $TOTAL 通过，$lim_n 项受限（未计入通过）${RST}"
        $LIMITED | ForEach-Object { Write-Host "  ${YEL}·${RST} $_" }
        Write-Host "${DIM}补齐后重跑才是全绿：winget install Gyan.FFmpeg（或渲染时 --ffmpeg <bin目录> 显式指定）${RST}"
        if ($FULL) { Write-Host "${GRN}样例：3 / 3 同基线${RST}" }
    }
    exit 0
}
Write-Host "${RED}自测：$pass_n / $TOTAL 过，$fail_n 失败${RST}"
$FAILED | ForEach-Object { Write-Host "  ${RED}·${RST} $_" }
if ($lim_n -gt 0) { $LIMITED | ForEach-Object { Write-Host "  ${YEL}受限${RST} $_" } }
if ($EX_FAIL -gt 0) { Write-Host "${RED}样例：$EX_FAIL 项与基线不符${RST}" }
exit 1
