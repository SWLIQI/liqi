# 独立主包说明

本包是 `liqi-video-forge v7.5.4` 独立主技能：以 7.5.2 市场版运行核心为权威规则源，合并完整版的 examples、fixtures、release、历史归档与维护自测。

本包**不包含**专家团。七角色专家团是独立 skill `liqi-crew`，需另行安装。

## 验证

```bash
node scripts/check_skill.mjs .
LIQI_PACKAGE_CHECK=1 bash scripts/run_all_checks.sh --full
```

`LIQI_PACKAGE_CHECK=1` 只验当前包体，不读取或改写用户已安装副本；外部副本同步状态属于未查，不计入通过。
