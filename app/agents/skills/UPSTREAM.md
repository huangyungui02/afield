# 飞猪 Skill 来源

- 官方仓库：https://github.com/alibaba-flyai/flyai-skill
- 路径：`app/agents/skills/flyai/`，Skill metadata 版本 `1.0.15`。
- 官方说明：https://flyai.open.fliggy.com/docs/quickstart
- 本地副本来自本机已有缓存，2026-11-05 对照官方 SKILL.md 与车票/酒店文档核验。
- SKILL.md 使用上游的 `references/` 文档说明查询参数，快速开始移除了列出命令的步骤。本地执行说明使用 `call_flyai(args=[...])` 调用查询命令，安装配置在本地终端进行，查询使用会话中已确定的旅行日期。
- `references/search-flight.md` 的输出示例使用实际航班响应中的 `ticketPrice` 字段，价格为十进制字符串 `"400.00"`。相关上游记录见 [Issue #65](https://github.com/alibaba-flyai/flyai-skill/issues/65) 和 [PR #73](https://github.com/alibaba-flyai/flyai-skill/pull/73)。
- `LICENSE` 保留官方 MIT 许可。应用自己的规划规则位于 `app/agents/prompts/instructions.md`。
