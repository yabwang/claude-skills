---
description: 生成博客与知识库映射报告，检查待刷新文章与知识库缺口
---

在当前 wang-blogs 仓库运行 blog-kit 的映射检查：

1. 执行脚本：

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/kb_map.py" $ARGUMENTS
   ```

   若 `${CLAUDE_PLUGIN_ROOT}` 不可用，改为本插件目录下的 `scripts/kb_map.py`。
   常用参数：`--write` 把报告写入知识库 `projects/Blog/博客知识库映射.md`、`--json` 输出 JSON、`--top N` 控制未发布主题条数、`--wiki <path>` 指定知识库、`--map-file <path>` 指定映射文件。

2. 向用户汇报：
   - 映射覆盖率与待刷新文章（知识库更新日期晚于博客）
   - 未映射的博客文章及其候选知识库笔记
   - 知识库 `wiki/topics` 中尚未发布为博客的条目（按日期倒序）
   - 映射文件告警（不存在的博客路径或笔记名）

3. 映射关系以 `<wiki>/projects/Blog/kb-blog-map.json` 为准，结构为 `{"updated": "YYYY-MM-DD", "mappings": [{"blog": "docs/ai/xxx.md", "wiki": ["NoteStem"]}]}`。用户确认候选后，编辑该文件并重新运行脚本校验；不要自动写入未经用户确认的映射。

4. 用户要求生成或更新报告文件时，加 `--write` 写入 `<wiki>/projects/Blog/博客知识库映射.md`。
