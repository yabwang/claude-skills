---
description: 检查 llm-wiki 知识库健康并汇总可修复项
---

在知识库运行 wiki-lint（只读检查，不改文件）：

1. 执行：

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/wiki_lint_runner.py" $ARGUMENTS
   ```

   若 `${CLAUDE_PLUGIN_ROOT}` 不可用，改为本插件目录下的 `scripts/wiki_lint_runner.py`。
   参数：`--wiki <path>` 指定知识库路径、`--top N` 控制明细显示条数。

2. 汇报检查结果：
   - 连接密度与各目录出链情况
   - 孤立页面、单链/双链页面、无出链笔记
   - 断链、concepts/entities 缺 sources 字段
   - `build_index.py --check` 的缺摘要清单
   重点列出可操作的修复项（断链、缺 sources、缺摘要、无出链）。

3. 只做检查与汇报，不自动修改文件；用户确认后再按库内 `CLAUDE.md` 的 Lint 规则修复，修复后运行 `python3 <wiki>/scripts/build_index.py` 重建 `index.md`。
