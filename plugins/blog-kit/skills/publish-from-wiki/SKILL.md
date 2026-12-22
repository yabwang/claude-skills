---
name: publish-from-wiki
description: 从本地 llm-wiki 知识库的主题笔记生成或刷新 wang-blogs 的 AI 文章。当用户要求把知识库主题发布为博客文章、根据知识库写一篇 AI 文章、或用知识库素材刷新已有文章时使用。流程包含冲突检查、按博客 AI 文章规则写作、更新侧边栏与索引、运行 blog-lint 与 docs:build，不执行 git commit 或推送。
---

# 从知识库发布博客文章

在 wang-blogs 仓库内，把 llm-wiki 的 `wiki/topics`（可配合 `wiki/concepts`、`wiki/sources`）内容转成符合仓库 `CLAUDE.md`「AI 文章发布规则」的 `docs/ai/` 文章。

## 输入参数

`$ARGUMENTS` 支持的写法：

| 参数 | 说明 |
|---|---|
| `<主题文件名或关键词>` | 匹配 `wiki/topics` 的文件名（可不带日期前缀与 `.md`，如 `2026-10-26-DSPy技术介绍` 或 `DSPy技术介绍`），或作为关键词检索候选 |
| `--wiki <path>` | 指定 llm-wiki 知识库路径 |
| `--slug <slug>` | 指定新文章文件名（不含 `.md`） |
| `--update <docs/ai/xxx.md>` | 刷新已有文章，不新建 |
| `--draft` | 只写文章文件，不更新侧边栏与 `docs/ai/index.md` |

## 工作流程

1. 定位素材
   - 运行检索脚本：

     ```bash
     python3 "${CLAUDE_PLUGIN_ROOT}/skills/publish-from-wiki/scripts/find_wiki_material.py" <主题名或关键词> [--wiki <path>]
     ```

     若 `${CLAUDE_PLUGIN_ROOT}` 不可用，改用本技能目录下的 `scripts/find_wiki_material.py`。
   - 知识库路径优先级：`--wiki` > 环境变量 `OBSIDIAN_VAULT`（兼容 `LLM_WIKI_PATH`）> 自动探测（当前目录向上查找 → Obsidian vault 注册表 → 常见候选目录 `~/IdeaProjects/llm-wiki`、`~/Documents/Obsidian/wiki-kb`、`~/Documents/Obsidian`）。
   - 返回多个候选时，列出标题、日期与摘要让用户选择，不自行挑选；无匹配时报告并停止。

2. 读取素材与仓库规则
   - 读取命中的 `wiki/topics/<主题>.md` 全文，按需读取其引用的 `wiki/concepts/`、`wiki/sources/`。
   - 读取当前仓库 `CLAUDE.md` 的「AI 文章发布规则」与「博客写作流程」；仓库规则与本文冲突时以仓库规则为准。
   - 读取 `docs/.vitepress/config.ts` 中的 `aiSidebar` 与 `docs/ai/index.md`。

3. 冲突检查
   - 在 `docs/ai/` 已发布文章中搜索同主题内容，核对主题、标题、slug、结论、版本口径与 API 名称；有重叠时完成合并、差异化定位、互链（`/ai/<slug>`）或版本说明，不并存矛盾结论。

4. 生成或刷新文章
   - 新文章写到 `docs/ai/<slug>.md`。slug 默认取英文 kebab-case，写入前向用户确认；`--slug` 指定的直接使用。
   - `--update <path>` 模式在原文章上增量修订，保留未过时内容，不回溯改写其它旧文；仓库规则要求旧文章保留既有样式时，沿用该文既有结构与格式。
   - frontmatter 只写 `order`（新文章取 `docs/ai` 现有最大 order + 1，或按用户指定）与可选的一句话 `description`，不写 `type`、`id`、`created`、`updated`。
   - 结构：一个 H1、一行 `> 主题：...`、中文编号章节 `## 一、...`（可含 `### 1.1 ...`）、末尾 `## N、小结`，其后可选 `## 参考资料`。
   - 公开边界：不写内部组织、项目、系统、客户名称，内网 URL、内部路径或非公开数据；把知识库 wikilink（`[[...]]`）改写为普通文字，参考资料只使用公开的官方 URL 或站内已有的 `/ai/<slug>`。
   - 文风：中文陈述句成段，无加粗、无 emoji、无第二人称（你/您），不用套话（首先、其次、综上所述、值得注意、赋能、强大、颠覆），对比用表格；代码块语法正确（JSON 无注释）、写明框架版本，不编造未核实的 API。
   - 素材不足以支撑成文（缺来源、缺结论）时，列出缺口询问用户，不编造内容。

5. 更新导航（未指定 `--draft` 时）
   - `docs/.vitepress/config.ts`：在 `aiSidebar` 合适分组新增或更新 `{ text: ..., link: '/ai/<slug>' }`。
   - `docs/ai/index.md`：在对应分类新增或更新指向 `/ai/<slug>` 的条目。

6. 校验与汇报
   - 新文章运行：

     ```bash
     python3 "${CLAUDE_PLUGIN_ROOT}/scripts/blog_lint.py" "docs/ai/<slug>.md" --strict
     ```

     `--update` 修改旧文时运行不带 `--strict` 的默认检查（只校验新增行禁用项）；若用户要求整篇按新规范改写，再使用 `--strict`。
   - 运行 `npm run docs:build`，失败时修复后重跑。
   - 汇报素材来源、写入文件、导航改动、校验结果，并给出 diff 摘要；不执行 `git commit` / `git push`，提示用户审阅后提交（示例：`feat: 添加 [Topic] 博客文章`）。
