# Yabwang's Claude Skills

个人使用的 Claude Code Skills 仓库，包含跨项目通用的 AI 工作流。

## 安装

在 Claude Code 中运行：

```
/install-marketplace https://github.com/yabwang/claude-skills
```

或手动添加到 `~/.claude/plugins/known_marketplaces.json`：

```json
{
  "yabwang-skills": "https://github.com/yabwang/claude-skills"
}
```

## 可用 Skills

### blog-updater

基于本地 llm-wiki 知识库更新博客 AI 最新进展文章。数据源仅限知识库，不联网搜索；按目标仓库 `CLAUDE.md` 的 AI 文章规则增量写入；不执行 git commit / push。

- `/yabwang-skills:blog-updater:update-ai-blog` - 更新 AI 博客文章
- `/yabwang-skills:blog-updater:update-latest` - 快速更新命令
- 知识库路径：`--wiki <path>` > 环境变量 `LLM_WIKI_PATH` > 自动探测 `~/IdeaProjects/llm-wiki`、`~/Documents/Obsidian/wiki-kb`、`~/Documents/Obsidian`
- 辅助脚本：`skills/update-ai-blog/scripts/fetch-news.py`，读取 `<wiki>/log.md` 与 `<wiki>/wiki/topics/` 窗口期内的线索（`--days`、`--since`、`--topic`、`--json`）

## 目录结构

```
claude-skills/
├── .claude-plugin/
│   └── marketplace.json
├── README.md
└── plugins/
    └── blog-updater/
        ├── .claude-plugin/
        │   └── plugin.json
        ├── skills/
        │   └── update-ai-blog/
        │       ├── SKILL.md
        │       ├── scripts/
        │       │   └── fetch-news.py
        │       └── references/
        │           └── template.md
        └── commands/
            └── update-latest.md
```

## 添加新 Skill

1. 在 `plugins/` 下创建新目录
2. 创建 `.claude-plugin/plugin.json`
3. 添加 `skills/` 或 `commands/`
4. 推送到 GitHub

## 许可证

MIT