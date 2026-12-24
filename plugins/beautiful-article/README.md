# beautiful-article

把任意素材（URL、PDF、DOCX、Markdown、纯文本、截图或粘贴内容）编辑、设计成一篇可离线打开和分享的单文件 HTML 网页长文。

beautiful-article turns a URL, PDF, DOCX, Markdown file, plain text, screenshot, or pasted material into a polished single-file HTML article that can be opened offline and shared directly. It uses the reacticle component protocol, eleven editorial themes, and a staged workflow with three explicit checkpoints. The output keeps all source information by default and can be exported to PDF when needed.

## 安装

```text
/plugin install beautiful-article --marketplace yabwang/claude-skills
```

本插件是第三方技能的内嵌副本，保留上游版本与许可证：

- 上游仓库：https://github.com/ConardLi/garden-skills
- 上游路径：`skills/beautiful-article`
- 版本：`0.1.0`
- 许可证：MIT，见本目录 `LICENSE`

## 结构

```
plugins/beautiful-article/
├── .claude-plugin/plugin.json
├── LICENSE
├── README.md
└── skills/
    └── beautiful-article/
        ├── SKILL.md
        ├── manifest.json
        ├── references/
        ├── theme-profiles/
        ├── scripts/
        └── assets/
```

技能正文、组件协议、主题配置与脚本均位于 `skills/beautiful-article/`，未做功能性修改。

## 使用

在对话中提供素材并要求生成网页文章，例如：

```text
把这篇文章做成一篇精美的单文件 HTML 长文
```

技能会按「素材 → 规划 → 确认 → 生成 → 终审 → 修复」流程推进。运行时通过 npm 安装最新 `reacticle`，需要本机具备 Node.js 与 npm。
