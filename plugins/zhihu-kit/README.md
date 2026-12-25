# zhihu-kit

知乎文章发布辅助：按知乎发布规范检查知乎版 Markdown，生成 1200×800 封面并校验，经用户确认后通过 ego-browser 发布或更新知乎文章并校验公开页结果。

## 命令

- `/yabwang-skills:zhihu-kit:zhihu-lint` - 检查知乎版 Markdown 是否符合知乎发布规范；脚本 `scripts/zhihu_lint.py`
- `/yabwang-skills:zhihu-kit:zhihu-cover` - 用 `templates/cover.html` 生成 1200×800 封面 HTML 与 PNG，执行 `window.__coverCheck()` 与 `scripts/check_cover.py` 校验
- `/yabwang-skills:zhihu-kit:zhihu-publish` - 将博客文章适配为知乎版，运行 lint，可选配图与封面，经用户明确确认后发布或更新知乎文章并校验

## 脚本用法

在知识库仓库根目录（或任意目录）：

```bash
python3 plugins/zhihu-kit/scripts/zhihu_lint.py projects/Blog/example-zhihu.md
python3 plugins/zhihu-kit/scripts/zhihu_lint.py --json
python3 plugins/zhihu-kit/scripts/check_cover.py projects/Blog/assets/example-cover.png --html projects/Blog/assets/example-cover.html
python3 -m unittest discover -s plugins/zhihu-kit/tests
```

`zhihu_lint.py` 不传路径时默认查找当前目录的 `projects/Blog/*-zhihu.md`；传目录时递归匹配 `*-zhihu.md`；传单个文件时检查该 `.md`。可用 `--deny` 或环境变量 `ZHIHU_LINT_DENY` 追加禁用词。

## 检查规则

- 结构：无 frontmatter；唯一 H1 位于正文第一行；`> 主题：...` 位于首个二级标题前；首个二级标题前有导读表格（含「适合读者」「读完可获得」）；`## 一、...` 连续编号；`### 1.1 ...` 与章节匹配；最后一个编号章节为「小结」；尾部仅允许「延伸阅读」「参考资料」且顺序正确
- 图片：相对 `assets/` 路径或公开 URL；图片后紧跟 `图 N：...` 图注且编号连续
- 链接与边界：禁止 wikilink、本地或站内相对链接、个人知识库与项目路径引用、本地路径与内部地址
- 文风：零加粗、零 emoji、无第二人称、无套话
- 代码：代码块标注语言（警告）、未闭合报错、JSON 代码块不得有注释

规则、关键词与全部中文提示文案位于 `config/zhihu-kit.json`。

## 目录结构

```
plugins/zhihu-kit/
├── .claude-plugin/plugin.json
├── README.md
├── commands/
│   ├── zhihu-cover.md
│   ├── zhihu-lint.md
│   └── zhihu-publish.md
├── config/
│   └── zhihu-kit.json
├── scripts/
│   ├── check_cover.py
│   └── zhihu_lint.py
├── skills/
│   ├── publish-to-zhihu/SKILL.md
│   └── zhihu-cover/SKILL.md
├── templates/
│   └── cover.html
└── tests/
    ├── fixtures/
    ├── test_check_cover.py
    ├── test_plugin_metadata.py
    └── test_zhihu_lint.py
```
