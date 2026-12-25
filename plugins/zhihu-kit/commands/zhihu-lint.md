---
description: 检查知乎版 Markdown 是否符合知乎发布规范
---

运行 zhihu-kit 的知乎版文章检查。

1. 执行脚本：

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/zhihu_lint.py" $ARGUMENTS
   ```

   若 `${CLAUDE_PLUGIN_ROOT}` 不可用，改为本插件目录下的 `scripts/zhihu_lint.py`。

2. 汇报脚本输出：按文件分组列出错误与警告的位置、规则和原因；不自动改写文件。
3. 常用参数：无参数时默认查找当前目录的 `projects/Blog/*-zhihu.md`；`--json` 输出 JSON；`--deny 词1,词2` 追加禁用词（也可用环境变量 `ZHIHU_LINT_DENY`）；`<path>...` 指定文件或目录（目录递归匹配 `*-zhihu.md`）。
4. 用户要求修复时，按知识库 `projects/Blog/知乎发布规范.md` 逐条处理；没有该文件时按脚本提示的规则修正。
