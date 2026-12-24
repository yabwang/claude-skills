# 节点形状库

形状按语义固定，跨风格一致。风格只改变配色、圆角、描边、阴影和排版密度，不改变节点语义对应的形状。

## 1. 形状与语义

| 元素 | 形状 | SVG 要点 |
|---|---|---|
| 服务/API | 圆角矩形 | `<rect rx="8">` |
| 数据库 | 圆柱 | 顶椭圆 + 矩形 + 底椭圆弧 |
| 网关/LB | 菱形或六边形 | `<polygon>` |
| 消息队列 | 带波浪矩形 | 矩形 + 顶部波浪 path |
| 缓存 | 小圆柱 + 闪电 | 圆柱 + 闪电 path |
| 外部系统 | 虚线矩形 | `stroke-dasharray="6 4"` |
| 用户 | 圆 + 人形 | `<circle>` + 人形 path |
| 定时任务 | 圆 + 钟 | `<circle>` + 钟 path |
| LLM | 双框矩形 | 实线内框 + 外侧 4px 虚线外框 |
| Agent | 六边形 | 顶点见下方公式 |
| Vector Store | 环柱体 | 圆柱 + 顶部薄环 `<ellipse ry="4~5">` |
| Prompt/Context | 卷轴矩形 | 矩形两端加半圆弧 |
| Tool/Function | 扳手矩形 | 圆角矩形 + 左上角小三角 |
| Memory | 书型矩形 | 矩形 + 左侧竖线书脊 |

## 2. 尺寸规则

- 宽不小于 80px，高不小于 36px。
- 宽度估算：中文字符数 × 14 + 英文字符数 × 8 + 24；高度 40px 到 64px，按文字行数调整。
- 同层节点等宽等高；层内水平间距不小于 80px，层间垂直间距不小于 100px。
- 节点坐标与宽高必须全部取整。

## 3. 基础形状写法

以下坐标均为示例，实际绘制时保持整数并替换为真实坐标。`{prefix}` 表示当前风格 id 前缀（`ce-`、`ei-`、`ob-`）。

### 3.1 服务 / API

```xml
<rect x="240" y="200" width="140" height="48" rx="8" fill="#FFFFFF" stroke="#3B82F6" stroke-width="2"/>
<text x="310" y="224" text-anchor="middle" font-family="Inter, PingFang SC, sans-serif" font-size="13" fill="#0F172A" dominant-baseline="central">订单服务</text>
```

### 3.2 数据库（圆柱）

由顶椭圆、中间矩形、底椭圆弧三段组成；三段描边色一致时视为同一拼接体，不触发重叠告警。

```xml
<ellipse cx="310" cy="330" rx="30" ry="8" fill="#FFFFFF" stroke="#10B981" stroke-width="2"/>
<rect x="280" y="330" width="60" height="40" fill="#FFFFFF" stroke="#10B981" stroke-width="2"/>
<path data-role="decoration" d="M280,370 a30,8 0 0 0 60,0" fill="none" stroke="#10B981" stroke-width="2"/>
<text x="310" y="350" text-anchor="middle" font-family="Inter, PingFang SC, sans-serif" font-size="12" fill="#0F172A" dominant-baseline="central">订单库</text>
```

### 3.3 网关 / 负载均衡（菱形）

```xml
<polygon points="310,180 350,204 310,228 270,204" fill="#FFFFFF" stroke="#7C3AED" stroke-width="2"/>
<text x="310" y="204" text-anchor="middle" font-family="Inter, PingFang SC, sans-serif" font-size="12" fill="#0F172A" dominant-baseline="central">网关</text>
```

### 3.4 用户（圆 + 人形）

人形使用 `<path data-role="decoration">` 绘制，线条保持整数。

```xml
<circle cx="120" cy="120" r="20" fill="#FFFFFF" stroke="#DB2777" stroke-width="2"/>
<path data-role="decoration" d="M112,126 a8,8 0 0 1 16,0 M120,112 a4,4 0 1 0 0.1,0" fill="none" stroke="#DB2777" stroke-width="2"/>
<text x="120" y="152" text-anchor="middle" font-family="Inter, PingFang SC, sans-serif" font-size="12" fill="#0F172A" dominant-baseline="central">用户</text>
```

### 3.5 Agent（六边形）

以 `(cx, cy)` 为中心，半径 `r`，顶点为：

`(cx, cy-r)`、`(cx+0.87r, cy-0.5r)`、`(cx+0.87r, cy+0.5r)`、`(cx, cy+r)`、`(cx-0.87r, cy+0.5r)`、`(cx-0.87r, cy-0.5r)`。

坐标取整后再写入 `points`。

### 3.6 LLM（双框矩形）

```xml
<rect x="232" y="196" width="156" height="56" rx="8" fill="none" stroke="#6366F1" stroke-width="1.5" stroke-dasharray="4 4"/>
<rect x="240" y="204" width="140" height="40" rx="8" fill="#FFFFFF" stroke="#6366F1" stroke-width="2"/>
<text x="310" y="224" text-anchor="middle" font-family="Inter, PingFang SC, sans-serif" font-size="13" fill="#0F172A" dominant-baseline="central">LLM</text>
```

### 3.7 外部系统（虚线矩形）

```xml
<rect x="520" y="200" width="140" height="48" rx="8" fill="#FFFFFF" stroke="#64748B" stroke-width="1.5" stroke-dasharray="6 4"/>
<text x="590" y="224" text-anchor="middle" font-family="Inter, PingFang SC, sans-serif" font-size="13" fill="#0F172A" dominant-baseline="central">外部支付</text>
```

### 3.8 其余形状要点

| 形状 | 实现要点 |
|---|---|
| 消息队列 | 矩形主体加顶部三段波浪 path，波浪 path 标 `data-role="decoration"` |
| 缓存 | 小圆柱（同数据库）加内部闪电 path，闪电标 `data-role="decoration"` |
| 定时任务 | `<circle>` 加钟表指针短线，短线不加 marker、长度小于 20px，会被识别为图标短线 |
| Vector Store | 数据库圆柱顶部叠加 `<ellipse ry="4~5">` 表示环柱体 |
| Prompt/Context | 圆角矩形两端各加一个半圆弧，弧线标 `data-role="decoration"` |
| Tool/Function | 圆角矩形加左上角小三角 path，三角标 `data-role="decoration"` |
| Memory | 矩形左侧距边缘 10px 处加一条竖线充当书脊 |

## 4. 装饰元素约束

1. 图标、徽章、内部线条等非连接线元素必须标 `data-role="decoration"`。
2. 节点内部装饰 path 如果有 `stroke` 且 `fill="none"`，并且 bbox 超过 32×32，必须通过 `data-role="decoration"` 排除出连接线判定。
3. 所有装饰元素与节点边框、文字保持间距，避免被校验脚本判定为文字溢出或形状重叠。
4. 卡片式风格的顶条与图标徽章属于装饰元素，同时必须保留语义色对应关系。
