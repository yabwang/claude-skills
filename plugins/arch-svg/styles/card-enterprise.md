# card-enterprise（卡片式企业）

## 适用场景

企业级系统架构、跨团队方案、内部 Wiki、需要清晰层级和语义色标识的架构说明图。

## 形状与排版语言

- 白色卡片，圆角 `rx=10`，描边 `1.5px`，颜色 `#E2E8F0`。
- 轻阴影 `opacity=0.06`，只使用一层。
- 卡片顶部 6px 彩色色条，左上角 24×24 图标徽章。
- 标题 13px 加粗，正文 11px。
- 无渐变；分层使用浅灰分隔带或语义色低透明度背景带。

## 字体

- 正文与标题：`"Inter", "PingFang SC", -apple-system, sans-serif`
- 等宽：`"SF Mono", "JetBrains Mono", Consolas, monospace`

## 色板

| 角色 | 色值 |
|---|---|
| 背景 / 卡片底 | `#FFFFFF` |
| 层分隔带 | `#F1F5F9` 或语义色 `opacity="0.04"` |
| 卡片描边 | `#E2E8F0` |
| 用户 | `#DB2777` |
| 网关 | `#7C3AED` |
| 服务 | `#3B82F6` |
| 数据库 | `#10B981` |
| 缓存 / 消息队列 | `#F59E0B` |
| 中间件 | `#6366F1` |
| 外部系统 | `#64748B` |
| 徽章浅填 | 对应语义色 + `opacity="0.12"` |
| 文字主 / 次 | `#0F172A` / `#475569` |
| 连接线 / 强调 | `#94A3B8` / `#3B82F6`（2.5px） |
| 图例背景 / 描边 | `#FFFFFF` / `#E2E8F0` |

顶条与徽章颜色：用户 `#DB2777`、网关 `#7C3AED`、服务 `#3B82F6`、数据库 `#10B981`、缓存与消息队列 `#F59E0B`、中间件 `#6366F1`、外部系统 `#64748B`。Agent、LLM 等扩展类型可归入中间件 `#6366F1`，或在同一张图内保持统一语义色。

## 语义箭头

| 语义 | 颜色 | 线型 | 粗细 |
|---|---|---|---|
| 同步 | `#94A3B8` | 实线 | 2 |
| 异步 | `#94A3B8` | `4 2` | 1.5 |
| 数据写入 | `#10B981` | `5 3` | 2 |
| 依赖 | `#CBD5E1` | `2 3` | 1 |
| 关键路径 | `#3B82F6` | 实线 | 2.5 |

## SVG defs 片段

```xml
<filter id="ce-card">
  <feDropShadow dx="0" dy="1" stdDeviation="2" flood-color="#0F172A" flood-opacity="0.06"/>
</filter>
<marker id="ce-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">
  <path d="M0,0 L10,5 L0,10 z" fill="#94A3B8"/>
</marker>
<marker id="ce-arrow-accent" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">
  <path d="M0,0 L10,5 L0,10 z" fill="#3B82F6"/>
</marker>
```

## 节点结构

```xml
<g filter="url(#ce-card)">
  <rect x="40" y="40" width="160" height="64" rx="10" fill="#FFFFFF" stroke="#E2E8F0" stroke-width="1.5"/>
  <path d="M50,40 h140 a10,10 0 0 1 10,10 v0 h-160 v0 a10,10 0 0 1 10,-10 z" fill="#3B82F6"/>
  <rect x="52" y="56" width="24" height="24" rx="6" fill="#3B82F6" opacity="0.12"/>
  <text x="84" y="68" font-family="Inter, PingFang SC, sans-serif" font-size="13" font-weight="bold" fill="#0F172A" dominant-baseline="central">订单服务</text>
  <text x="84" y="84" font-family="Inter, PingFang SC, sans-serif" font-size="11" fill="#475569" dominant-baseline="central">Order Service</text>
</g>
```

## 使用规则

1. 同层节点使用同一种卡片尺寸与顶条颜色；`width` 至少 80，`height` 至少 36。
2. 每个 `<text>` 显式设置字体、字号、填充色与 `dominant-baseline`；正文用 `central` 居中。
3. 图标徽章是装饰元素，`data-role="decoration"`，不参与连接线判定。
4. 强调色 `#3B82F6` 只表达一种含义；关键路径需要同时用线宽区分。
5. 所有 id 使用 `ce-` 前缀；图例容器 id 为 `ce-legend`。
6. 图例内样本使用真实形状加对应顶条或语义色，样本线使用带前缀的独立 marker id（如 `ce-legend-arrow`）。

## 图例配色

| 项 | 取值 |
|---|---|
| 图例背景 | `#FFFFFF` |
| 图例描边 | `#E2E8F0` |
| 图例文字 | `#475569` |
| 图例 id | `ce-legend` |
| 全局 id 前缀 | `ce-` |
