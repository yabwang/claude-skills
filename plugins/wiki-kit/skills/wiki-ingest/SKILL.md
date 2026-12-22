---
name: wiki-ingest
description: 把原始材料摄入 llm-wiki 知识库：在 wiki/sources 建文献笔记、在 wiki/concepts 或 entities 提炼永久笔记、建立双向链接、运行 build_index.py 重建索引并追加 log.md。当用户提供 raw/ 文档、文章、笔记或想法并要求摄入或 ingest 到知识库时使用。含内部标识或业务数据的资料写入 internal/，不写入 wiki/。
---

# 知识库摄入（Ingest）

按 `llm-wiki` 的卡片盒流程把原始材料转成文献笔记与永久笔记。库内 `CLAUDE.md` 与本技能冲突时，以库内规则为准。

## 输入参数

`$ARGUMENTS` 可包含：

| 参数 | 说明 |
|---|---|
| `<来源路径或主题>` | `raw/articles/...` 等原始文件路径，或要摄入的材料说明 |
| `--wiki <path>` | 指定知识库路径 |
| `--internal` | 强制按内部资料处理，写入 `internal/` |

## 1. 解析知识库路径

优先级：`--wiki` > 环境变量 `LLM_WIKI_PATH` > 自动探测（`~/IdeaProjects/llm-wiki`、`~/Documents/Obsidian/wiki-kb`、`~/Documents/Obsidian`，需存在 `wiki/` 目录）。

```bash
VAULT="${LLM_WIKI_PATH:-$HOME/IdeaProjects/llm-wiki}"
[ -d "$VAULT/wiki" ] || VAULT="$HOME/Documents/Obsidian/wiki-kb"
[ -d "$VAULT/wiki" ] || VAULT="$HOME/Documents/Obsidian"
```

无法定位时报告并停止，不要新建或猜测路径。

## 2. 阅读规则与原始材料

- 阅读 `<wiki>/CLAUDE.md`（规范管辖权、同步边界、笔记类型、frontmatter、命名规则）与 `<wiki>/templates/llm-wiki-templates.md`（各类模板）。
- 阅读原始来源全文；`raw/` 只读，不得修改或删除。
- 如果来源不在 `raw/` 下且是待归档的原始文献，提示用户先放入 `raw/articles/`（或对应子目录），不要擅自移动。

## 3. 同步边界判断（先于写入）

| 内容 | 落点 |
|---|---|
| 去除内部标识与业务数据后，方法或概念可跨组织、跨项目复用 | `wiki/` |
| 含内部组织/人员/客户/系统/项目名称、非公开数据、内网 URL、内部路径、配置、日志、表结构、接口字段 | `internal/` |

以下任一成立即按内部资料处理：包含内部主体名称、非公开业务数据、内部 URL/路径/配置、内部流程或计划、来源受限且未抽象、与其他笔记组合后可反推内部情况。

- 内部资料写入 `<wiki>/internal/`（可用 `--internal` 强制），**不得写入 `wiki/`**。
- 若当前环境没有 `internal/` 目录（例如个人电脑未同步内部目录），报告并停止，提示用户到具备内部目录的环境处理；不要把内部内容改写到 `wiki/`。
- `wiki/` 不得引用 `internal/`；`internal/` 可以引用 `wiki/`。

## 4. 摄入流程

1. **创建文献笔记**：在 `<wiki>/wiki/sources/` 新建 `Source-<简短标题>.md`，按模板写来源信息、核心观点、详细摘要、创建的笔记。frontmatter 含 `type: source`、`id`、`created`、`updated`。
2. **提炼永久笔记**：在 `<wiki>/wiki/concepts/` 或 `<wiki>/wiki/entities/` 新建笔记，一卡一想法、完整句子、独立可读：
   - 首行为 `# 标题`，随后用 `> 一句话摘要` blockquote 作为 index 摘要来源（不可省略）
   - 定义、核心要点、与其他笔记的关联、来源等章节按模板
   - 概念/实体笔记的 frontmatter 含 `type`、`id`、`created`、`updated`、`sources`（指向 `[[Source-...]]`）
3. **分配 ID**：格式 `YYYY-MM-DD-NNN`（3 位当日序号）。扫描库内 `id: YYYY-MM-DD-` 取最大序号 +1；同一批多篇依次递增；已有 ID 不可改。
4. **建立双向链接**：每条新笔记至少链接 1–3 个现有笔记（`[[笔记名]]`），并在被链接的旧笔记「与其他笔记的关联」中补回链。
5. **更新索引**：运行 `python3 <wiki>/scripts/build_index.py` 重建 `index.md`。不要手工编辑 `index.md`。
6. **更新日志**：在 `<wiki>/log.md` 顶部 `# Wiki 日志` 之后追加本次记录，格式参照库内现有条目：`## YYYY-MM-DD ingest | 标题`，写明创建/更新的笔记、核心观点与连接到的笔记。

## 5. 校验与汇报

- 运行 `python3 <wiki>/scripts/wiki_lint.py --top 20`，确认新笔记没有断链、缺 sources 字段等问题（孤立/单链为提示项，可尽力补链）。
- 汇报：创建或更新的笔记文件（带路径）、分配的新 ID、建立的双向链接、是否触发 `internal/` 路由、lint 检查结果。

## 6. 禁止事项

- 不修改 `raw/` 与用户原始材料
- 不手工编辑 `index.md`（只能由 `build_index.py` 生成）
- 不把内部名称、内网 URL、内部路径或非公开数据写入 `wiki/`、`index.md` 或 `log.md`
- 不修改已有笔记的 ID；不覆盖用户已有内容，优先增量更新并补链接
- 一次摄入一个来源，保持笔记围绕一个核心概念
