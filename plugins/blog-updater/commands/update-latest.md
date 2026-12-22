---
description: 基于知识库快速更新博客 AI 最新进展文章
---

按 update-ai-blog 技能流程执行：

1. 读取当前仓库 `CLAUDE.md` 的「AI 文章发布规则」，检查 `docs/ai/latest-developments.md`、侧边栏与 `docs/ai/index.md`。
2. 运行知识库脚本读取窗口期线索（默认最近 7 天；$ARGUMENTS 可映射为 `--days`、`--since`、`--topic` 或 `--wiki`）。
3. 筛选可公开的 AI 动态，跳过内部信息，按仓库规则增量写入 `docs/ai/latest-developments.md`。
4. 运行 `npm run docs:build` 验证，汇报变更；不执行 git commit / push。
