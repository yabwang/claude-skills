---
description: 拉取抖音收藏夹并生成 Markdown 清单（可选 AI 相关筛选）
argument-hint: [--ai-only] [--out-dir 目录] [--date YYYY-MM-DD]
---

使用 douyin-kit 的 `douyin-favorites` 技能处理：$ARGUMENTS

读取 `${CLAUDE_PLUGIN_ROOT}/skills/douyin-favorites/SKILL.md`，按其流程确认 douyin-open-cli 登录态、分页拉取收藏并生成 Markdown 清单。
