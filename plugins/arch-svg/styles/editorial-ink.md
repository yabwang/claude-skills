# editorial-ink（排版墨色）

## 适用场景

白皮书、对外博客、高密度信息图、黑白打印，以及需要以排版层级而非颜色区分主次的架构说明。

## 形状与排版语言

- 黑白灰为主，不使用彩色。
- 主描边 2px，副描边 1px，卡片圆角 `rx=3`。
- 层级通过线宽、字号、字重与深浅灰区分。
- 强调节点使用 `#0A0A0A` 深色填充配白色文字；每张图只允许一个强调主题。

## 字体

- 正文与标题：`"Inter", "PingFang SC", "Microsoft YaHei", -apple-system, sans-serif`
- 等宽：`"SF Mono", "JetBrains Mono", Consolas, monospace`

## 色板

| 角色 | 色值 |
|---|---|
| 背景 | `#FFFFFF` |
| 主描边 / 副描边 | `#0A0A0A` / `#4A4A4A` |
| 节点填充 | `#F5F5F5` |
| 强调节点填充 / 文字 | `#0A0A0A` / `#FFFFFF` |
| 文字主 / 次 / 注释 | `#0A0A0A` / `#4A4A4A` / `#767676` |
| 连接线（1.5px） / 强调线（2.5px） | `#4A4A4A` / `#0A0A0A` |
| 分隔线、图例描边 | `#D0D0D0` |

## 语义箭头

| 语义 | 颜色 | 线型 | 粗细 |
|---|---|---|---|
| 同步 | `#4A4A4A` | 实线 | 1.5 |
| 异步 | `#4A4A4A` | `6 4` | 1.5 |
| 数据写入 | `#4A4A4A` | `5 3` | 2 |
| 依赖 | `#D0D0D0` | `2 3` | 1 |
| 关键路径 | `#0A0A0A` | 实线 | 2.5 |

## SVG defs 片段

```xml
<marker id="ei-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">
  <path d="M0,0 L10,5 L0,10 z" fill="#4A4A4A"/>
</marker>
<marker id="ei-arrow-accent" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">
  <path d="M0,0 L10,5 L0,10 z" fill="#0A0A0A"/>
</marker>
```

## 使用规则

1. 普通节点使用 `#F5F5F5` 填充与副描边 `#4A4A4A`；核心或边界节点使用主描边 `#0A0A0A` 2px。
2. 重点节点使用 `#0A0A0A` 填充和 `#FFFFFF` 文字，数量控制在 1 到 2 个。
3. 不使用渐变与彩色阴影；背景保持纯白，保证打印可读。
4. 所有 `<text>` 显式设置字体、字号、填充色与 `dominant-baseline`；不要依赖默认黑色继承。
5. 所有 id 使用 `ei-` 前缀；图例容器 id 为 `ei-legend`。
6. 图例内样本使用真实形状加灰阶区分，样本线使用带前缀的独立 marker id（如 `ei-legend-arrow`）。

## 图例配色

| 项 | 取值 |
|---|---|
| 图例背景 | `#FFFFFF` |
| 图例描边 | `#D0D0D0` |
| 图例文字 | `#4A4A4A` |
| 图例 id | `ei-legend` |
| 全局 id 前缀 | `ei-` |
