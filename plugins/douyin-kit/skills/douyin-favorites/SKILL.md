---
name: douyin-favorites
description: 拉取抖音收藏夹全量作品并生成 Markdown 清单，支持按 AI 相关关键词筛选（--ai-only）。当用户要导出/读取抖音收藏、筛选收藏中的 AI 视频、更新抖音收藏清单时使用。依赖 douyin-open-cli 的登录态。
---

# 抖音收藏夹导出（douyin-favorites）

用 `douyin-open-cli user favorites` 分页拉取收藏夹，生成 Markdown 清单。默认输出到当前目录的 `douyin/抖音收藏夹-<日期>.md`，并把 `<out-dir>/videos/` 中已有视频笔记按作品链接挂上详情链接。

## 输入参数

`$ARGUMENTS` 支持：

| 参数 | 说明 |
|---|---|
| `--ai-only` | 只保留含详情且命中 AI 相关关键词的条目（用户只关心 AI 收藏时默认使用） |
| `--out-dir <path>` | 输出目录，默认 `douyin`（在知识库仓库根目录执行即写入 `<vault>/douyin`） |
| `--date YYYY-MM-DD` | 文件名与导出日期，默认当天 |
| `--filename <name>` | 覆盖输出文件名 |

## 前置检查

运行前确认 `douyin-open-cli` 已安装且已登录：

```bash
command -v douyin-open-cli
douyin-open-cli auth status
```

返回 `logged_in: false` 或缺 `douyin-open-cli` 时按以下步骤处理，不要自行假设已登录：

- 未安装：按官方安装指南安装，脚本可能因过期 PPE 请求头报 400，需去掉 `x-tt-env` / `x-use-ppe` 后重试。
- 未登录：执行 `douyin-open-cli auth login --begin`，把返回的 `qr_image_path` 以 Markdown 图片嵌入发给用户，提示其用抖音扫码并阅读 CLI 使用说明；用户回复确认后执行 `douyin-open-cli auth login --complete` 核对结果。不要打印 token 或 cookie。

## 执行

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/douyin_favorites.py" --ai-only --out-dir douyin
```

`${CLAUDE_PLUGIN_ROOT}` 不可用时，改用本技能所在插件目录下的 `scripts/douyin_favorites.py`。

脚本行为：

1. 校验登录态，读取 CLI 版本。
2. 以 `Count=30`、微秒时间戳 `MaxTime=Cursor` 串行分页拉全量收藏，按 `ItemIds` 去重。
3. 记录带详情的条目与仅返回 ID 的条目，统计服务端 `FilterReason` 数量。
4. `--ai-only` 时用 `config/douyin-kit.json` 的 `ai_keywords` 正则匹配标题、文案、话题、作者名，并按 `manual_include_ids` / `manual_exclude_ids` 人工复核修正。
5. 输出 Markdown；`<out-dir>/videos/*.md` 中出现对应视频链接时，在条目下补 `- 详情笔记：[[笔记名]]`。
6. stdout 输出 JSON 摘要（`ok`、`path`、`total`、`detail`、`only_ids`、`kept`、`filtered`、`pages`、`cli_version`）。

## 汇报

用中文简要汇报：

- 输出文件路径与是否启用 `--ai-only`
- 原始收藏数、保留条目数、仅返回 ID 数、被服务端过滤数
- 已知限制：仅返回 ID 的条目接口未提供详情，`--ai-only` 不会纳入；不要把整份清单原文贴到对话里

## 注意事项

- 不批量高速请求，分页之间已有 0.4 秒间隔；不要并发请求多个分页。
- 不需要修改 `douyin/` 以外的同步目录；不自动执行 git commit / push。
- 关键词与人工名单集中在 `config/douyin-kit.json`，调整筛选口径只改配置。
