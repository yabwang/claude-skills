# arch-svg

Claude Code 画图插件：根据文字描述生成自包含、通过校验的 SVG 架构图。

本插件按 `arch-svg 插件复刻指南` 重建，只保留 `draw` 命令与 3 套配色风格，不包含飞书上传命令。

## 安装

```text
/plugin install arch-svg --marketplace yabwang/claude-skills
```

## 命令

| 命令 | 作用 |
|---|---|
| `/arch-svg:draw` | 根据文字描述生成自包含、通过校验的 SVG 架构图，内置 3 套配色，可选布局与输出路径 |

## 配色风格

| 风格 | 适用场景 | id 前缀 |
|---|---|---|
| `card-enterprise` | 企业级系统架构、跨团队方案、内部 Wiki；白卡片 + 顶部色条 + 徽章 | `ce-` |
| `editorial-ink` | 白皮书、对外博客、高密度信息图、黑白打印；黑白灰排版 | `ei-` |
| `outline-blueprint` | 浅色卡片、分组清晰、无阴影无渐变；适合控制面与数据面、对比方案 | `ob-` |

## 用法

```text
/arch-svg:draw 画一张订单服务架构图，包含用户、网关、订单服务、订单库，使用 card-enterprise 风格
```

支持参数：

- `--style card-enterprise|editorial-ink|outline-blueprint`
- `--layout layered|flow|grid|radial`
- `--out <path>`，默认 `./architecture.svg`；目标文件已存在时必须先确认覆盖
- `--title <title>`，写入 SVG `<title>`，不影响文件名

## 目录结构

```
plugins/arch-svg/
├── .claude-plugin/plugin.json
├── README.md
├── commands/
│   └── draw.md
├── agents/
│   └── svg-validator.md
├── styles/
│   ├── _principles.md
│   ├── card-enterprise.md
│   ├── editorial-ink.md
│   └── outline-blueprint.md
├── elements/
│   ├── shapes.md
│   ├── connections.md
│   └── layout.md
├── scripts/
│   └── validate-svg.py
├── resources/
│   └── messages.json
├── examples/
│   ├── scenarios.md
│   └── card-enterprise-architecture.svg
└── tests/
    ├── test_validate_svg.py
    ├── test_metadata.py
    └── test_command_contracts.py
```

## 依赖

- Python 3（校验脚本只用标准库）
- `xmllint`（可选，缺失时用校验脚本检查 XML）
- `qlmanage`（macOS 自带，用于 SVG 转 PNG 视觉自审；其他平台缺少时命令会报告视觉自审未执行）

## 校验

```bash
python3 plugins/arch-svg/scripts/validate-svg.py architecture.svg
python3 plugins/arch-svg/scripts/validate-svg.py architecture.svg --json
python3 -m unittest discover plugins/arch-svg/tests
```
