# 飞猪 Skill 来源

- 官方仓库：https://github.com/alibaba-flyai/flyai-skill
- 路径：`app/agents/skills/flyai/`，Skill metadata 版本 `1.0.15`。
- 官方说明：https://flyai.open.fliggy.com/docs/quickstart
- 本地副本来自本机已有缓存，2026-11-05 对照官方 SKILL.md 与车票/酒店文档核验。
- SKILL.md 的命令文档阅读指令已还原为上游的 `references/` 阅读方式；增加本地执行说明：通过 `call_flyai(args=[...])` 调用查询/帮助命令，安装配置由用户完成，日期使用 `current_time`；其余上游内容保留。
- `LICENSE` 保留官方 MIT 许可。应用自己的规划规则位于 `app/agents/prompts/instructions.md`。
