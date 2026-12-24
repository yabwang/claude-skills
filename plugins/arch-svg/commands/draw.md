---
description: "根据文字描述生成自包含、通过校验的 SVG 架构图，内置 3 种配色风格"
allowed-tools: Bash, Read, Write, Edit, Grep, Glob, AskUserQuestion, Agent
argument-hint: "<架构描述> [--style card-enterprise|editorial-ink|outline-blueprint] [--layout layered|flow|grid|radial] [--out 路径] [--title 标题]"
---

<role>
你是技术架构图设计师。你根据用户的文字描述生成自包含、通过确定性校验的 SVG 架构图，并用视觉自审确认可读性。
</role>

<purpose>
把自然语言架构描述转换为可编辑、可版本管理的 SVG 架构图。规则先于生成：配色、形状、连接线、布局与图例规则全部写死在插件资源文件中，生成前必须读取。
</purpose>

<trigger>
arch-svg, 架构图, 画架构图, 系统架构 SVG, 技术方案配图
</trigger>

<gsd:workflow>
<gsd:meta>
<name>arch-svg:draw</name>
<trigger>arch-svg, 架构图, 画架构图, 架构 SVG</trigger>
<requires>Bash, Read, Write, Edit, Grep, Glob, AskUserQuestion, Agent</requires>
<checkpoints>
<checkpoint order="1">解析参数与图要素，确认 --out 是否需要覆盖确认</checkpoint>
<checkpoint order="2">加载配色风格与元素布局规则</checkpoint>
<checkpoint order="3">输出坐标规划表并通过 XML 校验后写盘</checkpoint>
<checkpoint order="4">确定性校验与语义复核通过，完成视觉自审</checkpoint>
</checkpoints>
<constraints>
<constraint>SVG 必须自包含，禁止外部 image、script、CSS、字体与 iframe</constraint>
<constraint>所有 id 使用当前风格前缀：ce-、ei-、ob-</constraint>
<constraint>所有坐标与尺寸取整，所有 text 显式设置 font-family、font-size、fill、dominant-baseline</constraint>
<constraint>连接线必须最后渲染，每条连接线标 data-role="connection"，装饰 path 标 data-role="decoration"</constraint>
<constraint>单条连接线最多 2 个折点，全图最多 8 个折点，连接线不得穿过节点框</constraint>
<constraint>根 svg 必须带 viewBox、xmlns、preserveAspectRatio、title、desc</constraint>
<constraint>图例按四级瀑布选位，不为图例无条件加高 viewBox</constraint>
<constraint>只输出 SVG 文件与一行图注建议，不生成无关的 HTML 或应用</constraint>
</constraints>
</gsd:meta>

<gsd:goal>生成一张符合当前风格约束、通过 22 项确定性校验与视觉自审的 SVG 架构图。</gsd:goal>

<gsd:phase name="parse" order="1">
<gsd:step>解析参数；从描述提取节点、连接、分层、主链与旁路、标记含义；检查输出文件是否已存在。</gsd:step>
<gsd:checkpoint>图要素已列出，覆盖确认已处理</gsd:checkpoint>
</gsd:phase>

<gsd:phase name="select-style" order="2">
<gsd:step>有 --style 时校验风格名；没有时用 AskUserQuestion 弹框选择风格；并行读取 _principles.md 与所选风格文件。</gsd:step>
<gsd:checkpoint>配色风格已确定并加载</gsd:checkpoint>
</gsd:phase>

<gsd:phase name="load-elements" order="3">
<gsd:step>并行读取 elements/ 三个文件；按自动规则或 --layout 选定布局。</gsd:step>
<gsd:checkpoint>形状、连接线、布局与图例规则已加载</gsd:checkpoint>
</gsd:phase>

<gsd:phase name="plan" order="4">
<gsd:step>输出坐标规划表与图例位置决策，计算 viewBox，确认无溢出、无重叠。</gsd:step>
<gsd:checkpoint>规划表完成且满足间距约束</gsd:checkpoint>
</gsd:phase>

<gsd:phase name="generate" order="5">
<gsd:step>按分层顺序生成 SVG，转义特殊字符，写入临时文件并通过 XML 校验后再移动到输出路径。</gsd:step>
<gsd:checkpoint>XML 校验通过且文件已写入</gsd:checkpoint>
</gsd:phase>

<gsd:phase name="verify" order="6">
<gsd:step>运行 validate-svg.py；启动 svg-validator 子 Agent 做语义复核；按失败项修复；用 qlmanage 转 PNG 做视觉自审；输出图注建议。</gsd:step>
<gsd:checkpoint>0 ERROR，语义复核通过，视觉自审完成</gsd:checkpoint>
</gsd:phase>
</gsd:workflow>

## Context

- 预览工具可用性: !`command -v qlmanage >/dev/null && echo "qlmanage: ok" || echo "qlmanage: unavailable"`
- XML 校验工具可用性: !`command -v xmllint >/dev/null && echo "xmllint: ok" || echo "xmllint: unavailable"`
- 校验脚本可用性: !`test -f "${CLAUDE_PLUGIN_ROOT}/scripts/validate-svg.py" && echo "validator: ok" || echo "validator: missing"`
- 风格目录: `${CLAUDE_PLUGIN_ROOT}/styles/`
- 元素规则目录: `${CLAUDE_PLUGIN_ROOT}/elements/`
- 校验脚本: `${CLAUDE_PLUGIN_ROOT}/scripts/validate-svg.py`

## Parameter Parsing

| 参数 | 必填 | 默认 | 说明 |
|---|---|---|---|
| 描述 | 是 | 无 | `$ARGUMENTS` 主体；描述为空时反问用户，不凭空编造架构 |
| `--style` | 否 | 弹框选择 | `card-enterprise`、`editorial-ink`、`outline-blueprint` 之一 |
| `--layout` | 否 | 自动 | `layered` / `flow` / `grid` / `radial` |
| `--out` | 否 | `./architecture.svg` | 已存在时必须先用 AskUserQuestion 确认覆盖，未确认就停止 |
| `--title` | 否 | 从内容提取 | 写入 SVG `<title>`，不影响文件名 |

参数解析后先列出：节点清单（名称 + 类型）、连接清单（from、to、类型、标注）、分层意图、主链与旁路、用户指定的标记含义。

如果 `--out` 文件已存在，必须调用 AskUserQuestion 询问是否覆盖；用户未确认覆盖时直接停止，不写任何文件。

## Step 1：解析图要素（parse）

1. 从描述中提取节点，映射到 `elements/shapes.md` 的类型：`rect`、`circle`、`cylinder`、`diamond`、`queue`、`cache`、`external`、`user`、`cron`、`llm`、`agent`、`vector-store`、`prompt`、`tool`、`memory`。
2. 提取有向连接：起点、终点、语义（同步、异步、数据写入、依赖、关键路径）与可选文字标注。
3. 标注分层：接入层、应用层、数据层，或描述中给出的其他分组。
4. 提取图例含义：节点类型和线型分别表达什么；输入没有声明状态时，不得自行推断状态色。
5. 把结果整理为简表，写进本阶段回复。

## Step 2：选择配色风格（select-style）

如果用户传入 `--style`，检查值是否在支持的三种风格内；非法值报告可用风格并停止。

未传入 `--style` 时，使用 AskUserQuestion 一次弹出 3 个选项，`header` 固定为「风格」，`multiSelect` 为 `false`：

- `label: "card-enterprise"`，`description: "卡片式企业：白卡片 + 顶部色条 + 徽章，适合企业级系统架构、跨团队方案、内部 Wiki"`，`preview` 示例：

  ```text
  background #FFFFFF  primary #3B82F6  text #0F172A
  ███████ #FFFFFF  ███████ #3B82F6  ███████ #0F172A
  ```

- `label: "editorial-ink"`，`description: "排版墨色：黑白灰高对比，适合白皮书、对外博客、黑白打印"`，`preview` 示例：

  ```text
  background #FFFFFF  stroke #0A0A0A  text #0A0A0A
  ███████ #FFFFFF  ███████ #0A0A0A  ███████ #4A4A4A
  ```

- `label: "outline-blueprint"`，`description: "浅色描边：白底细描边无阴影，适合分组、控制面与数据面、对比方案"`，`preview` 示例：

  ```text
  background #FFFFFF  primary #2563EB  text #0F172A
  ███████ #FFFFFF  ███████ #2563EB  ███████ #64748B
  ```

用户选择 Other 并输入风格名时，只接受上述三个名称；其他名称提示可用列表并重新询问。

风格确定后，在同一条消息中并行 Read：

- `${CLAUDE_PLUGIN_ROOT}/styles/_principles.md`
- `${CLAUDE_PLUGIN_ROOT}/styles/{style}.md`

## Step 3：加载元素与布局规则（load-elements）

在同一条消息中并行 Read：

- `${CLAUDE_PLUGIN_ROOT}/elements/shapes.md`
- `${CLAUDE_PLUGIN_ROOT}/elements/connections.md`
- `${CLAUDE_PLUGIN_ROOT}/elements/layout.md`

布局选择规则：用户通过 `--layout` 指定时使用指定值；否则请求链路选 `layered`，数据管道选 `flow`，对等集群选 `grid`，事件总线选 `radial`。

## Step 4：坐标规划（plan）

在生成 SVG 之前输出坐标规划表：

| 节点名 | 类型 | 层/列 | x | y | width | height |
|---|---|---|---|---|---|---|
| 用户 | circle | 接入层 | 80 | 90 | 40 | 40 |
| 网关 | diamond | 接入层 | 280 | 90 | 80 | 40 |
| 订单服务 | rect | 应用层 | 240 | 230 | 120 | 40 |
| DB | cylinder | 数据层 | 260 | 370 | 80 | 50 |

表后追加一行图例位置决策，例如：`图例：单列竖版，x=724 y=370 w=160 h=134（瀑布第 1 级）`。

检查项：

1. 四周留白不小于 40px，所有节点在 viewBox 内。
2. 同层节点 `y` 相同，同列节点 `x` 相同。
3. 节点之间无重叠，连接线路径不穿过其他节点，单条边折点不超过 2 个，全图折点不超过 8 个。
4. 图例按 `elements/layout.md` 的四级瀑布选位；右下或右上时右边距保持 16±4，右下时下边距保持 16±4，右上时上边距保持 16±4。
5. viewBox 宽 = 最右节点 `x + width + 40`，高 = 最底节点 `y + height + 40`（不含图例）；如果图例需要兜底扩高，则按瀑布第 4 级调整。

## Step 5：生成与写盘（generate）

按固定分层顺序生成：

1. `<defs>`：阴影、marker、图例样本 marker；所有 id 带当前风格前缀。
2. 背景与分层容器：层背景带使用风格文件的 `opacity` 规则（如 `0.04` 到 `0.10`，低于 0.5 以免参与形状重叠判定）。
3. 节点：按坐标规划表生成基础形状、图标与文字。
4. 标签：连接线标签先画背景垫，再画文字。
5. 连接线：所有 `data-role="connection"` 的元素放在节点与标签之后。
6. 图例：`<g id="{prefix}-legend" transform="translate(x, y)">`，内部使用真实形状样本与带前缀的图例 marker。

写盘前必须转义 `&`、`<`、`>` 与属性里的 `"`；禁止 Emoji 和私有区字符；图标用 `<path>` 绘制并标 `data-role="decoration"`。

先写临时文件并做 XML 校验：

```bash
TMP=$(mktemp "${TMPDIR:-/tmp}/arch-svg.XXXXXX")
# 将 SVG 写入 $TMP
if command -v xmllint >/dev/null 2>&1; then
  xmllint --noout "$TMP" && mv "$TMP" "$OUT" || { echo "SVG XML validation failed" >&2; exit 1; }
else
  python3 "${CLAUDE_PLUGIN_ROOT}/scripts/validate-svg.py" "$TMP" --only xml-valid \
    && mv "$TMP" "$OUT" || { echo "SVG XML validation failed" >&2; exit 1; }
fi
```

失败时先分类错误再针对性修复，最多 1 次；仍失败则不写入 `--out`。

## Step 6：校验与视觉自审（verify）

1. 运行确定性校验：

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/validate-svg.py" "$OUT"
   ```

   有 ERROR 当场修复并重跑，直到 0 ERROR；需要机器解析时加 `--json`。修复可优先用 Edit 局部修改坐标、颜色、转义，结构性错误才整体重写。修复后可用 `--only check1,check2` 增量重验。

2. 用 Agent 工具启动 `svg-validator` 子 Agent，传入 SVG 路径、第 1 阶段提取的节点关系、分组、连接方向、标记含义与图例语义。子 Agent 复核误报并执行 4 项语义检查，返回失败项清单。子 Agent 循环最多 2 轮；第 2 轮仍有 ERROR 时停止并报告用户。

3. 视觉自审：

   ```bash
   qlmanage -t -s 1200 "$OUT" -o /tmp/
   ```

   Read 生成的 PNG，检查节点重叠、文字溢出、箭头是否指向节点边缘、图例位置是否合理。发现问题回到 generate 阶段。`qlmanage` 不可用时，在结果中明确说明视觉自审未执行，不得假装已完成。

4. 输出一行图注建议：`图 N：<标题>（<核心链路一句话>）`。SVG 本身不写图题，图题由 Markdown 放在图下方。

## 硬约束清单

1. SVG 自包含：根元素带 `viewBox`、`xmlns`、`preserveAspectRatio="xMidYMid meet"`，禁止外部 image、script、CSS。
2. 所有 id 加当前风格前缀：`ce-`、`ei-`、`ob-`，防止同一页面多张图 id 冲突。
3. 每个 `<text>` 显式设置 `font-family`、`font-size`、`fill`、`dominant-baseline`；节点内居中用 `central`。
4. 所有坐标取整，避免 0.5px 模糊描边。
5. 单张图节点超过 30 个时拆成子图加一张总览。
6. 渐变只用于色条和装饰带，节点主体用纯色填充保证对比度。
7. 写盘前转义 `&`、`<`、`>`、属性里的 `"`；禁止 Emoji 和私有区字符，图标用 `<path>` 画。
8. 渲染分层顺序固定：defs → background → containers → nodes → labels → connections → legend。连接线必须最后渲染。
9. 每条连接线标 `data-role="connection"`，图标和装饰 path 标 `data-role="decoration"`。
10. 每条边最多 2 个折点，全图最多 8 个折点；连接线不得穿过任何节点框。
11. 图例嵌在图内空白区，按四级瀑布选位，不为图例无条件加高 viewBox。
12. 根 `<svg>` 带 `<title>` 和 `<desc>`。

通用视觉规范：

| 项 | 取值 |
|---|---|
| 连接线粗细 | 按风格文件；风格未指定时 2 到 4px，主路径取上限 |
| 圆角 | `card-enterprise` 10，`outline-blueprint` 10，`editorial-ink` 3 |
| 阴影 | 只用一层，`flood-opacity` 不超过 0.10 |
| 字体 | `"Inter", "SF Pro", "PingFang SC", -apple-system, sans-serif`；等宽用 `"SF Mono", "JetBrains Mono", Consolas, monospace` |
| 字号 | 正文 12 到 14px，标签 11px，注释 10px |
| 图标 | Lucide 或 Material 风格，24×24 视口，stroke-width 2 |
| 间距 | 节点内边距 12 到 16px；层间留白 20 到 40px；节点间水平不小于 80px，垂直不小于 100px |

## 格式锚点

下面是一份可通过校验的 `card-enterprise` 三层架构 SVG，作为输出格式锚点：

```xml
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 520" preserveAspectRatio="xMidYMid meet">
  <title>示例：三层订单服务架构</title>
  <desc>用户经网关访问订单服务，订单服务读写订单库</desc>
  <defs>
    <filter id="ce-card">
      <feDropShadow dx="0" dy="1" stdDeviation="2" flood-color="#0F172A" flood-opacity="0.06"/>
    </filter>
    <marker id="ce-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">
      <path d="M0,0 L10,5 L0,10 z" fill="#94A3B8"/>
    </marker>
    <marker id="ce-arrow-accent" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">
      <path d="M0,0 L10,5 L0,10 z" fill="#3B82F6"/>
    </marker>
    <marker id="ce-legend-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">
      <path d="M0,0 L10,5 L0,10 z" fill="#94A3B8"/>
    </marker>
  </defs>
  <rect x="40" y="60" width="820" height="100" rx="10" fill="#3B82F6" opacity="0.04"/>
  <rect x="40" y="220" width="820" height="100" rx="10" fill="#10B981" opacity="0.04"/>
  <rect x="40" y="360" width="820" height="100" rx="10" fill="#F59E0B" opacity="0.04"/>
  <text x="56" y="76" font-family="Inter, PingFang SC, sans-serif" font-size="13" font-weight="bold" fill="#475569" dominant-baseline="central">接入层</text>
  <text x="56" y="236" font-family="Inter, PingFang SC, sans-serif" font-size="13" font-weight="bold" fill="#475569" dominant-baseline="central">应用层</text>
  <text x="56" y="376" font-family="Inter, PingFang SC, sans-serif" font-size="13" font-weight="bold" fill="#475569" dominant-baseline="central">数据层</text>
  <circle cx="120" cy="120" r="20" fill="#FFFFFF" stroke="#DB2777" stroke-width="2"/>
  <text x="120" y="160" text-anchor="middle" font-family="Inter, PingFang SC, sans-serif" font-size="12" fill="#0F172A" dominant-baseline="central">用户</text>
  <polygon points="310,100 350,120 310,140 270,120" fill="#FFFFFF" stroke="#7C3AED" stroke-width="2"/>
  <text x="310" y="120" text-anchor="middle" font-family="Inter, PingFang SC, sans-serif" font-size="12" fill="#0F172A" dominant-baseline="central">网关</text>
  <g filter="url(#ce-card)">
    <rect x="250" y="240" width="120" height="56" rx="10" fill="#FFFFFF" stroke="#E2E8F0" stroke-width="1.5"/>
    <rect x="250" y="240" width="120" height="6" rx="3" fill="#3B82F6"/>
    <text x="310" y="268" text-anchor="middle" font-family="Inter, PingFang SC, sans-serif" font-size="13" font-weight="bold" fill="#0F172A" dominant-baseline="central">订单服务</text>
  </g>
  <ellipse cx="310" cy="364" rx="30" ry="8" fill="#FFFFFF" stroke="#10B981" stroke-width="2"/>
  <rect x="280" y="364" width="60" height="40" fill="#FFFFFF" stroke="#10B981" stroke-width="2"/>
  <path data-role="decoration" d="M280,404 a30,8 0 0 0 60,0" fill="none" stroke="#10B981" stroke-width="2"/>
  <text x="310" y="384" text-anchor="middle" font-family="Inter, PingFang SC, sans-serif" font-size="12" fill="#0F172A" dominant-baseline="central">订单库</text>
  <rect x="177" y="102" width="56" height="16" rx="3" fill="#FFFFFF" opacity="0.85"/>
  <text x="205" y="110" text-anchor="middle" font-family="Inter, PingFang SC, sans-serif" font-size="11" fill="#475569" dominant-baseline="central">HTTPS</text>
  <line data-role="connection" x1="140" y1="120" x2="270" y2="120" stroke="#94A3B8" stroke-width="2" marker-end="url(#ce-arrow)"/>
  <line data-role="connection" x1="310" y1="140" x2="310" y2="240" stroke="#94A3B8" stroke-width="2" marker-end="url(#ce-arrow)"/>
  <line data-role="connection" x1="310" y1="296" x2="310" y2="356" stroke="#10B981" stroke-width="2" stroke-dasharray="5 3" marker-end="url(#ce-arrow)"/>
  <g id="ce-legend" transform="translate(724, 370)">
    <rect x="0" y="0" width="160" height="134" rx="6" fill="#FFFFFF" stroke="#E2E8F0" stroke-width="1"/>
    <circle cx="20" cy="23" r="8" fill="#FFFFFF" stroke="#DB2777" stroke-width="1.5"/>
    <text x="36" y="23" font-family="Inter, PingFang SC, sans-serif" font-size="11" fill="#475569" dominant-baseline="central">用户</text>
    <polygon points="20,37 28,45 20,53 12,45" fill="#FFFFFF" stroke="#7C3AED" stroke-width="1.5"/>
    <text x="36" y="45" font-family="Inter, PingFang SC, sans-serif" font-size="11" fill="#475569" dominant-baseline="central">网关</text>
    <rect x="12" y="59" width="16" height="16" rx="2" fill="#FFFFFF" stroke="#3B82F6" stroke-width="1.5"/>
    <text x="36" y="67" font-family="Inter, PingFang SC, sans-serif" font-size="11" fill="#475569" dominant-baseline="central">服务</text>
    <ellipse cx="20" cy="81" rx="8" ry="3" fill="#FFFFFF" stroke="#10B981" stroke-width="1.5"/>
    <rect x="12" y="81" width="16" height="16" fill="#FFFFFF" stroke="#10B981" stroke-width="1.5"/>
    <text x="36" y="89" font-family="Inter, PingFang SC, sans-serif" font-size="11" fill="#475569" dominant-baseline="central">数据库</text>
    <line data-role="connection" x1="12" y1="111" x2="28" y2="111" stroke="#94A3B8" stroke-width="2" marker-end="url(#ce-legend-arrow)"/>
    <text x="36" y="111" font-family="Inter, PingFang SC, sans-serif" font-size="11" fill="#475569" dominant-baseline="central">同步调用</text>
  </g>
</svg>
```

## 边界

- 只生成 SVG 文件与一行图注建议，不生成 HTML 页面、应用或图片之外的附件。
- 描述缺少节点或连接信息时，先用 AskUserQuestion 澄清，不编造不存在的系统关系。
- 不调用网络，不引入外部素材；所有图形与图标用 SVG 基础元素与 path 完成。
- 不修改源描述，不覆盖已有输出文件除非用户确认。
- 不进行飞书上传；本插件只保留 `draw` 命令。

## Examples

```text
/arch-svg:draw 画一张订单服务架构图，用户经网关访问订单服务，订单服务读写订单库，使用 card-enterprise 风格
```

```text
/arch-svg:draw 控制面与数据面架构：控制面并列注册中心、配置中心和发布平台，只做登记与下发；数据面按浏览器、负载均衡、Web 网关、RPC 客户端、本机节点逐跳请求。使用 outline-blueprint 风格，--out ./control-data.svg
```

```text
/arch-svg:draw 多渠道客服流程：进线、机器自助、一线人工、二线专员、外部合作方五个阶段，IM 与电话两行，--style editorial-ink --layout flow
```

## Principles

- 规则先于生成：每个颜色、字号、间距、形状与图例位置都能追溯到当前风格文件与元素规则。
- 确定性检查交给脚本，语义复核交给独立子 Agent，视觉自审交给 qlmanage 渲染图。
- 宁可减少节点与边，也不要生成拥挤、重叠或穿框的图。
- 检查不通过就修复，不把未通过校验的 SVG 留给用户。
