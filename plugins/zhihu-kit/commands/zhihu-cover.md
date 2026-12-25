---
description: 生成 1200×800 知乎文章封面（参数化模板 + 安全区校验 + PNG 校验）
argument-hint: "<标题或文章 slug> [--theme blue|emerald|violet] [--out <path>] [--badge <文案>] [--subtitle <文案>] [--tagline <文案>] [--chips <a,b,c>]"
---

使用 zhihu-kit 的 `zhihu-cover` 技能处理：$ARGUMENTS

先读取插件目录下的 `skills/zhihu-cover/SKILL.md`，按其流程填充 `${CLAUDE_PLUGIN_ROOT}/templates/cover.html`，用 ego-browser 渲染 1200×800 PNG，执行 `window.__coverCheck()` 与 `scripts/check_cover.py` 校验。未经用户确认，不上传封面、不更新线上文章，也不执行 git commit / push。
