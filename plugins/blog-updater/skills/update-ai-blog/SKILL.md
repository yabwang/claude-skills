---
name: update-ai-blog
description: 基于本地 llm-wiki 知识库更新博客的 AI 最新进展文章。当用户要求更新 AI 博客文章、生成 AI 最新动态时使用。数据源仅限知识库，不联网搜索，不执行 git 提交或推送。
---

# AI 博客更新器

从本地知识库（llm-wiki）窗口期内的摄入记录中整理公开的 AI 动态，增量更新博客的 AI 最新进展文章。

## 前置检查

1. 读取当前仓库 `CLAUDE.md` 的「AI 文章发布规则」与「博客写作流程」；仓库规则与本文冲突时以仓库规则为准。
2. 确认目标文件（默认 `docs/ai/latest-developments.md`）、`docs/.vitepress/config.ts` 中的 `aiSidebar` 与 `docs/ai/index.md` 里的对应条目。
3. 定位知识库路径：优先 `$ARGUMENTS` 中的 `--wiki <path>`，其次环境变量 `OBSIDIAN_VAULT`（兼容 `LLM_WIKI_PATH`），否则脚本按顺序自动探测（当前目录向上查找 → Obsidian vault 注册表 → 常见候选目录 `~/IdeaProjects/llm-wiki`、`~/Documents/Obsidian/wiki-kb`、`~/Documents/Obsidian`）。

## 工作流程

1. 读取知识库线索

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/skills/update-ai-blog/scripts/fetch-news.py" --days 7
   ```

   - 若 `${CLAUDE_PLUGIN_ROOT}` 不可用，改为本技能目录下的 `scripts/fetch-news.py`。
   - `$ARGUMENTS` 可映射为脚本参数：`--days 14`、`--since YYYY-MM-DD`、`--topic 关键词`、`--wiki <path>`、`--json`。
   - 脚本只读 `<wiki>/log.md` 中窗口期内的条目与 `<wiki>/wiki/topics/` 中窗口期内创建或更新的主题笔记，不联网。
   - 脚本报告未找到知识库或窗口期内没有条目时，直接报告并停止，不联网补数据，不写文件。

2. 筛选与脱敏
   - 只保留与 AI/LLM/Agent 相关、可以公开的事实。
   - 跳过包含内部信息的条目：内部组织、项目、系统、客户名称、内网 URL、内部路径、非公开业务数据；这些内容不得写进博客。
   - 只采用知识库中已有的事实与来源，不编造新闻、数据、日期或链接。

3. 冲突检查
   - 按仓库 `CLAUDE.md` 要求，先读 `docs/ai/` 已发布文章、侧边栏与 `docs/ai/index.md`，确认主题、标题、slug、结论、版本口径与 API 名称不存在冲突；有重叠时完成合并、差异化定位或互链。

4. 写入
   - 目标文件默认 `docs/ai/latest-developments.md`；`$ARGUMENTS` 含 `--target <path>` 时按指定路径写入（该参数不传给脚本）。
   - 增量更新：保留原有内容，把新条目放到文首（标题与主题行之后），不删除旧条目。
   - 目标文件是仓库里的存量旧文且仓库规则要求「旧文章保留既有样式」时，沿用该文既有结构与格式做增量，不回溯改写旧内容；新建文章或仓库无此约束时，严格按 `references/template.md` 与仓库新文章规则书写。
   - frontmatter 只保留 `order` 与可选 `description`。
   - 不写 wikilink（`[[...]]`），不引用个人知识库，不出现内部名称、内部 URL、内部路径。
   - 没有公开链接的条目只做事实陈述，不编造 URL。

5. 校验与汇报
   - 项目存在该脚本时运行 `npm run docs:build` 验证构建。
   - 汇报：读取了多少条知识库线索、采用与写入位置、因涉密跳过的条目、需要人工复核的点。
   - 不执行 `git commit` / `git push`；提示用户审阅后自行提交（示例：`feat: 更新 AI 最新进展博客 - YYYY-MM-DD`）。

## 注意事项

- 数据源仅限知识库：不要调用 WebSearch 或其他联网搜索工具补充内容。
- 正文使用中文，遵循仓库的正式去 AI 化文风要求（无加粗、无 emoji、无第二人称、不用套话、对比用表格）。
- 知识库条目若无法在不泄露内部信息的前提下改写，直接跳过并在汇报中说明。
