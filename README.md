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
- 知识库路径：`--wiki <path>` > 环境变量 `OBSIDIAN_VAULT`（兼容 `LLM_WIKI_PATH`）> 当前目录向上查找 > Obsidian vault 注册表（macOS）> 常见候选目录（`~/IdeaProjects/llm-wiki`、`~/Documents/Obsidian/wiki-kb`、`~/Documents/Obsidian`）
- 辅助脚本：`skills/update-ai-blog/scripts/fetch-news.py`，读取 `<wiki>/log.md` 与 `<wiki>/wiki/topics/` 窗口期内的线索（`--days`、`--since`、`--topic`、`--json`）

### blog-kit

博客仓库（wang-blogs）的辅助命令与技能：

- `/yabwang-skills:blog-kit:blog-lint` - 检查 `docs/ai` 文章是否符合 `CLAUDE.md` 的「AI 文章发布规则」
- `/yabwang-skills:blog-kit:publish-from-wiki` - 从 llm-wiki 主题笔记生成或刷新博客 AI 文章（`--update <path>` 刷新旧文、`--draft` 只写文件、`--slug` 指定文件名、`--wiki` 指定知识库）；素材检索脚本 `skills/publish-from-wiki/scripts/find_wiki_material.py`
- `/yabwang-skills:blog-kit:blog-kb-map` - 生成博客与知识库映射报告（已映射总览、待刷新、未映射博客的候选笔记、未发布为博客的 wiki topics、映射告警）；脚本 `scripts/kb_map.py`，映射关系以 `<wiki>/projects/Blog/kb-blog-map.json` 为准，`--write` 写入 `<wiki>/projects/Blog/博客知识库映射.md`

使用方式（在 wang-blogs 仓库根目录）：

```bash
python3 plugins/blog-kit/scripts/blog_lint.py              # 检查相对 HEAD 有变更的 docs/ai 文章
python3 plugins/blog-kit/scripts/blog_lint.py --all        # 检查全部文章
python3 plugins/blog-kit/scripts/blog_lint.py --all --strict
python3 plugins/blog-kit/scripts/blog_lint.py --json
```

默认新文章做完整检查（frontmatter、结构、去 AI 化文风、wikilink / 个人知识库引用 / 本地路径、JSON 注释、侧边栏与 `docs/ai/index.md` 登记）；存量旧文只检查新增行的禁用项。可用 `--deny` 或环境变量 `BLOG_LINT_DENY` 追加内部禁用词。

映射报告用法（同样在 wang-blogs 仓库根目录）：

```bash
python3 plugins/blog-kit/scripts/kb_map.py                  # 输出 Markdown 报告
python3 plugins/blog-kit/scripts/kb_map.py --write          # 写入 <wiki>/projects/Blog/博客知识库映射.md
python3 plugins/blog-kit/scripts/kb_map.py --json --top 30
```

映射文件 `kb-blog-map.json` 结构为 `{"updated": "YYYY-MM-DD", "mappings": [{"blog": "docs/ai/xxx.md", "wiki": ["NoteStem"]}]}`；报告中的候选匹配仅供确认，确认后手工写入映射文件。

### wiki-kit

llm-wiki 知识库的辅助命令与技能：

- `/yabwang-skills:wiki-kit:wiki-lint` - 运行 `scripts/wiki_lint.py` 与 `build_index.py --check` 并汇总可修复项（只读）；脚本 `scripts/wiki_lint_runner.py`，支持 `--wiki`、`--top N`
- `/yabwang-skills:wiki-kit:wiki-sync` - 通过 Obsidian Advanced URI 触发 Remotely Save 同步（含 dry-run）；不替代 Remotely Save 配置，不直接用 ossutil/rclone 操作 OSS
- `obsidian-sync` 技能 - 与 `wiki-sync` 共用同一同步流程（从全局 skill 迁入插件统一维护），库路径按环境变量或自动探测解析
- `wiki-ingest` 技能 - 把 `raw/` 材料摄入知识库：创建 `wiki/sources` 文献笔记与 `wiki/concepts`、`wiki/entities` 永久笔记，建立双向链接，运行 `build_index.py` 并追加 `log.md`；含内部信息的内容写入 `internal/` 而非 `wiki/`

知识库路径（各插件脚本统一）：`--wiki <path>` > 环境变量 `OBSIDIAN_VAULT`（兼容 `LLM_WIKI_PATH`，在每台机器的 `~/.claude/settings.json` 的 `env` 中配置）> 当前目录向上查找 > Obsidian vault 注册表（macOS `~/Library/Application Support/obsidian/obsidian.json`）> 常见候选目录。

### douyin-kit

抖音收藏整理与视频口播转写：

- `/yabwang-skills:douyin-kit:douyin-favorites` - 分页拉取抖音收藏夹并生成 Markdown 清单；`--ai-only` 按 `config/douyin-kit.json` 的 AI 关键词筛选，脚本 `scripts/douyin_favorites.py`，默认输出 `<out-dir>/抖音收藏夹-<日期>.md`（`--out-dir` 默认 `douyin`）
- `/yabwang-skills:douyin-kit:douyin-video-notes` - 把单条视频链接/ID 转为带时间戳口播逐字稿的 Markdown 笔记：ego-browser 经 CDP 捕获 `aweme/detail` 取元数据与媒体地址，ffmpeg 抽音频，本地 mlx-whisper 转写；脚本 `scripts/douyin_video_note.py`，默认输出 `douyin/videos/<标题>.md`
- 依赖：`ego-browser`、`douyin-open-cli`（已登录）、`ffmpeg`、`mlx_whisper`（Python 3.11+，uv 工具安装）；模型默认 `mlx-community/whisper-large-v3-turbo`，命中 `~/.cache/huggingface/hub/models--mlx-community--whisper-large-v3-turbo` 时自动离线加载
- 配置与模板：`config/douyin-kit.json`（页面标记、AI 关键词、术语校正表）、`templates/`（Markdown 模板）

使用方式（在知识库仓库根目录）：

```bash
python3 plugins/douyin-kit/scripts/douyin_favorites.py --ai-only --out-dir douyin
python3 plugins/douyin-kit/scripts/douyin_video_note.py "https://www.douyin.com/video/7710071435775140095" --out-dir douyin/videos
```

### arch-svg

技术架构矢量图：根据文字描述生成自包含、通过校验的 SVG 架构图，内置 3 种配色风格，只保留画图命令：

- `/yabwang-skills:arch-svg:draw` - 根据架构描述生成 SVG 架构图；支持 `--style card-enterprise|editorial-ink|outline-blueprint`、`--layout layered|flow|grid|radial`、`--out <path>`、`--title <title>`；目标文件已存在时必须先确认覆盖
- 规则资源：`styles/`（3 套配色与通用配色原理）、`elements/`（节点形状、连接线、布局与图例规范）、`agents/svg-validator.md`（只读语义校验子 Agent）
- 确定性校验：`scripts/validate-svg.py` 完成 22 项检查，支持 `--only` 与 `--json`；所有提示文案位于 `resources/messages.json`
- 依赖：Python 3（标准库）；`xmllint` 与 `qlmanage` 可选，`qlmanage` 缺失时视觉自审会明确报告未执行

```bash
python3 plugins/arch-svg/scripts/validate-svg.py architecture.svg
python3 -m unittest discover -s plugins/arch-svg/tests
```

### beautiful-article

把任意素材（URL、PDF、DOCX、Markdown、纯文本、截图或粘贴内容）编辑、设计成一篇可离线打开和分享的单文件 HTML 网页长文：

- 技能入口：`skills/beautiful-article/SKILL.md`，按「素材 → 规划 → 确认 → 生成 → 终审 → 修复」流程推进，默认保留 100% 信息
- 本插件是上游 `ConardLi/garden-skills` 中 `skills/beautiful-article` 的内嵌副本（版本 0.1.0，MIT，许可证见 `plugins/beautiful-article/LICENSE`），未做功能修改
- 运行时通过 npm 安装最新 `reacticle`，需要本机具备 Node.js 与 npm

### zhihu-kit

知乎文章发布辅助：

- `/yabwang-skills:zhihu-kit:zhihu-lint` - 检查知乎版 Markdown 是否符合知乎发布规范（结构、导读表格、编号章节、图注、链接边界与去 AI 化文风）；脚本 `scripts/zhihu_lint.py`
- `/yabwang-skills:zhihu-kit:zhihu-cover` - 用参数化 `templates/cover.html` 生成 1200×800 封面，ego-browser 渲染前调用 `window.__coverCheck()` 检查安全区、溢出与重叠，再用 `scripts/check_cover.py` 校验 PNG 尺寸与占位符
- `/yabwang-skills:zhihu-kit:zhihu-publish` - 从博客文章或本地草稿适配知乎版，运行 lint，可选配图与封面，经用户明确确认后通过 ego-browser 发布或更新文章、上传封面并校验公开页
- 规则、关键词与中文提示文案集中于 `config/zhihu-kit.json`；封面模板与检查脚本位于 `plugins/zhihu-kit/`
- 依赖：Python 3（标准库）；浏览器操作依赖 `ego-browser`；正文配图可选 `arch-svg` 与 `rsvg-convert`

```bash
python3 plugins/zhihu-kit/scripts/zhihu_lint.py projects/Blog/example-zhihu.md
python3 plugins/zhihu-kit/scripts/check_cover.py projects/Blog/assets/example-cover.png --html projects/Blog/assets/example-cover.html
python3 -m unittest discover -s plugins/zhihu-kit/tests
```

## 目录结构

```
claude-skills/
├── .claude-plugin/
│   └── marketplace.json
├── README.md
└── plugins/
    ├── arch-svg/
    │   ├── .claude-plugin/
    │   │   └── plugin.json
    │   ├── README.md
    │   ├── commands/
    │   │   └── draw.md
    │   ├── agents/
    │   │   └── svg-validator.md
    │   ├── styles/
    │   │   ├── _principles.md
    │   │   ├── card-enterprise.md
    │   │   ├── editorial-ink.md
    │   │   └── outline-blueprint.md
    │   ├── elements/
    │   │   ├── shapes.md
    │   │   ├── connections.md
    │   │   └── layout.md
    │   ├── scripts/
    │   │   └── validate-svg.py
    │   ├── resources/
    │   │   └── messages.json
    │   ├── examples/
    │   │   ├── scenarios.md
    │   │   └── card-enterprise-architecture.svg
    │   └── tests/
    │       ├── test_validate_svg.py
    │       ├── test_metadata.py
    │       └── test_command_contracts.py
    ├── beautiful-article/
    │   ├── .claude-plugin/
    │   │   └── plugin.json
    │   ├── LICENSE
    │   ├── README.md
    │   └── skills/
    │       └── beautiful-article/
    │           ├── SKILL.md
    │           ├── manifest.json
    │           ├── references/
    │           ├── theme-profiles/
    │           ├── scripts/
    │           └── assets/
    ├── blog-updater/
    │   ├── .claude-plugin/
    │   │   └── plugin.json
    │   ├── commands/
    │   │   └── update-latest.md
    │   └── skills/
    │       └── update-ai-blog/
    │           ├── SKILL.md
    │           ├── references/
    │           │   └── template.md
    │           └── scripts/
    │               └── fetch-news.py
    ├── blog-kit/
    │   ├── .claude-plugin/
    │   │   └── plugin.json
    │   ├── commands/
    │   │   ├── blog-kb-map.md
    │   │   ├── blog-lint.md
    │   │   └── publish-from-wiki.md
    │   ├── scripts/
    │   │   ├── blog_lint.py
    │   │   └── kb_map.py
    │   └── skills/
    │       └── publish-from-wiki/
    │           ├── SKILL.md
    │           └── scripts/
    │               └── find_wiki_material.py
    ├── douyin-kit/
    │   ├── .claude-plugin/
    │   │   └── plugin.json
    │   ├── commands/
    │   ├── config/
    │   ├── scripts/
    │   ├── skills/
    │   └── templates/
    ├── zhihu-kit/
    │   ├── .claude-plugin/
    │   │   └── plugin.json
    │   ├── commands/
    │   ├── config/
    │   ├── scripts/
    │   ├── skills/
    │   ├── templates/
    │   └── tests/
    └── wiki-kit/
        ├── .claude-plugin/
        │   └── plugin.json
        ├── commands/
        │   ├── wiki-lint.md
        │   └── wiki-sync.md
        ├── scripts/
        │   ├── resolve_wiki.py
        │   ├── wiki_common.py
        │   └── wiki_lint_runner.py
        └── skills/
            ├── obsidian-sync/
            │   └── SKILL.md
            └── wiki-ingest/
                └── SKILL.md
```

## 添加新 Skill

1. 在 `plugins/` 下创建新目录
2. 创建 `.claude-plugin/plugin.json`
3. 添加 `skills/` 或 `commands/`
4. 推送到 GitHub

## 许可证

MIT