# liqi-crew 变更日志

## 1.6.0 — 2026-11-28（独立 skill 发行）

- 专家团从主包集成形态拆出，根目录提供独立 `SKILL.md`，`name: liqi-crew`。
- 规则与机检底座移入 `base/`，绑定 `liqi-video-forge v7.5.3`。
- 保留七份角色定义与头像；修正嵌套路径、S0~S11、216 码 / 179 语义码与打斗十一码口径。
- 新增 `scripts/check_crew.mjs` 与 `npm test`，检查角色、底座版本、路径和包体边界。
- 主包 `liqi-video-forge` 不再包含专家团编排器、角色定义、头像或团队插件元数据。
- 验证：`npm test` 通过；`npm run test:base` 为 0 ERROR / 0 WARN；`npm run test:full` 为 35/35 全过、样例 3/3 同基线。
- 修复底座 `--full` 样例失败计数变量，并确保发布包保留样例 `decisions.jsonl`。
