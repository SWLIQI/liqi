# 交接契约：三段式 handoff 与「缺失即降级」协议

> 版本 v7.0.0（U20 + U21）。机检：`scripts/check_handoff.py <handoff.json>`；
> schema 事实源 `references/交接_schema.json`（`schema=liqi.handoff.v1`）。

## 一、为什么要有契约

liqi 的下游不是「人」，是两个同类 skill：`cinematic-video-prompt-engineer`（单镜诊断）与
`ai-shortfilm-prompts`（硬项清单）。三者各自都能跑，但**接口一直是口头约定**：
「我把分镜给你」「你把诊断给我」——给什么、给到什么粒度、对方缺席怎么办，全靠当时记得。

后果是两种沉默故障：
1. **传了个看起来像的文本**：下游拿到一堆散文，只能自己再解析一遍，解析错的地方没人知道；
2. **对方没装，流程静默少一段**：分镜出了、诊断没做、硬项没查，最后交付的包跟「全流程跑过」长得一模一样。

所以这段必须变成**结构化数据 + 可机检的降级记录**。

## 二、三段式：谁产出什么

| 段 | 产出者 | 交给谁 | 内容 | 缺席时 |
|---|---|---|---|---|
| ① 分镜骨架 | **liqi**（本包） | 下游两方 | 每镜 `shot_id` / `duration` / `skeleton`（六段正文）+ 资产 ID | **不可缺席**——没有骨架，下游无从下手 |
| ② 单镜诊断 | `cinematic-video-prompt-engineer` | 回 liqi | 每镜 `diagnosis`（一句问题定位 + 一句改法） | 降级：`available=false` + `degraded` 必填，liqi 用 Step 4 人工复核清单自判 |
| ③ 硬项清单 | `ai-shortfilm-prompts` | 回 liqi | 每镜 `hard_items`（必须出现的画面硬条件） | 降级：同上，改用包内「刚性约束」节的内置清单 |

**顺序不可乱**：① 出完才能出 ②③；②③ 的回填不改变 ① 的 `shot_id` 与 `duration`——
改了这两个字段，下游的诊断就挂在错误的镜上（**这是最容易发生、最难发现的错**，`check_handoff` 会报）。

## 三、降级协议（U20 · 「缺失即降级」）

规则三条，全部可机检：

1. **缺席必须显式**：`available: false`。不写 = 假称已跑过，`check_handoff` 直接 ERROR。
2. **降级三件事必填**：`degraded.reason`（为什么缺）/ `degraded.fallback`（用什么替代）/ `degraded.recorded: true`（已记进交付说明）。
   缺一项就 ERROR——「反正我知道」不算记录。
3. **降级不降标**：替代手段必须仍是**逐镜**的判定（用 liqi 内建的 Step 4 人工复核 + 刚性约束），
   不许退化成「整体看过没问题」。降级的是工具，不是判据。

**降级后的包要标注**：包首行写 `【降级】诊断段缺失：cinematic 未安装，改用内建复核` ——
让人一眼看出这份交付少跑了哪一段，而不是事后追问才知道。

## 四、字段速查

```json
{
  "schema": "liqi.handoff.v1",
  "task_id": "夜巡_EP01",
  "surface": { "model": "2.0", "ratio": "16:9", "track": "国内面" },
  "handoff": {
    "skeleton_from":     { "skill": "liqi-video-forge", "shots": 3 },
    "diagnosis_from":    { "skill": "cinematic-video-prompt-engineer", "available": true },
    "checklist_from":    { "skill": "ai-shortfilm-prompts", "available": false,
                           "degraded": { "reason": "未安装", "fallback": "包内刚性约束节逐镜核", "recorded": true } }
  },
  "shots": [
    { "shot_id": "S01P01", "duration": 5, "skeleton": "六段正文…", "assets": ["CHR-1"],
      "diagnosis": "中景偏平，改为低机位仰拍 15°", "hard_items": ["铁皮手电=有划痕灯罩"] }
  ]
}
```

约束：`surface.model ∈ {2.0, 2.5, H3}`；`ratio` 必须在 `model-limits.json` 的
`ratio_whitelist` 内；`track ∈ {国内面, 国际面}`；`shot_id` 形如 `S02P03`（可带子编号 `S02P03b`）且全局唯一；
`duration` 为正整数秒或 `-1`（模型自选）。②③ 标 `available: true` 时，**每镜**对应字段不得为空
——「拿到了却没落」，等于没拿。

## 五、不属于这段的事

- 不做自动改写：诊断只回填到 `diagnosis` 字段，改不改由作者决定（Step 4 人审三态）。
- 不传审美判断：硬项清单只收「必须出现/必须不出现」的可判定项，「气质对了」这类话不入 schema。
- 不承诺跨作品记忆：`task_id` 是本次交付的锚，换了任务就重开一份 handoff。
