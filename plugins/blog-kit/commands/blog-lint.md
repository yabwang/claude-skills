---
description: 检查博客 docs/ai 文章是否符合 AI 文章发布规则
---

在当前博客仓库（wang-blogs）运行 blog-lint 检查。

1. 执行脚本：

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/blog_lint.py" $ARGUMENTS
   ```

   若 `${CLAUDE_PLUGIN_ROOT}` 不可用，改为本插件目录下的 `scripts/blog_lint.py`。

2. 汇报脚本输出：按文件分组列出错误与警告的位置、规则和原因；如果没有参数，脚本默认检查相对 HEAD 有变更的 `docs/ai` 文章（存量旧文跳过风格与结构检查，只检查新增行的禁用项）。
3. 只做检查与汇报，不自动改写文件；用户要求修复时，再按仓库 `CLAUDE.md` 的「AI 文章发布规则」逐条处理。

常用参数：`--all` 检查全部文章、`--strict` 对全部目标按新文章标准检查、`--json` 输出 JSON、`--deny 词1,词2` 追加内部禁用词（也可用环境变量 `BLOG_LINT_DENY`）、`<path>...` 指定文件或目录。
