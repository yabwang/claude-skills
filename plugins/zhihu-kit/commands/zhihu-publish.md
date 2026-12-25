---
description: 将博客文章适配为知乎版并检查，经确认后发布或更新知乎文章
argument-hint: "<slug 或文章路径> [--draft-only] [--update <文章URL或ID>] [--no-cover] [--no-diagram]"
---

使用 zhihu-kit 的 `publish-to-zhihu` 技能处理：$ARGUMENTS

先读取插件目录下的 `skills/publish-to-zhihu/SKILL.md` 与知识库中的 `projects/Blog/知乎发布规范.md`，按流程完成素材定位、知乎版适配、`scripts/zhihu_lint.py` 检查、可选配图与封面，以及发布或更新后的页面校验。对外发布、更新文章或更换封面前必须向用户展示变更并取得明确确认；不执行 git commit / push。
