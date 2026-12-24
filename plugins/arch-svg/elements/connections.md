# 连接线类型与几何约束

## 1. 线型与语义

| 线型 | 语义 | 写法 |
|---|---|---|
| 实线 + 单箭头 | 同步调用 | `<line data-role="connection">` + marker |
| 虚线 `4 2` | 异步 / 事件 | `stroke-dasharray="4 2"` |
| 虚线 `5 3` | 数据写入 | 语义绿色或对应数据写入色 |
| 点线 `2 3`，无箭头 | 依赖 / 弱关系 | 浅灰 |
| 粗实线 + 双箭头 | 双向数据流 | `stroke-width="3"` + 起点与终点 marker |
| 曲线 | 跨层穿越 | `<path data-role="connection" d="M .. C ..">` |
| 粗实线 + 强调色 | 关键路径 | `stroke-width="3"` 或当前风格定义的关键路径宽度 |

每条连接线必须带 `data-role="connection"`。连接线的颜色、线型、粗细优先按当前风格文件的「语义箭头」表取值；风格未指定时，同步线 2px 到 4px，主路径取上限。

## 2. marker 模板

```xml
<marker id="{prefix}-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">
  <path d="M0,0 L10,5 L0,10 z" fill="{arrow-color}"/>
</marker>
<marker id="{prefix}-arrow-accent" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">
  <path d="M0,0 L10,5 L0,10 z" fill="{accent-color}"/>
</marker>
```

- `outline-blueprint` 的 `ob-arrow` 与 `ob-arrow-aux` 使用 `refX="10"`，其余风格使用 `refX="9"`。
- marker id 必须带当前风格的 id 前缀。
- 图例内使用的样本 marker 要使用独立 id，例如 `ce-legend-arrow`，不要复用全局 marker。

## 3. 几何约束

1. 优先使用直角折线，折点对齐网格；每条边最多 2 个折点，全图折点总数不超过 8 个。
2. 箭头端点停在节点边缘：
   - 矩形取连接线起点到矩形最近边的交点；
   - 圆形取 `cx ± r·cosθ`、`cy ± r·sinθ`；
   - 菱形与六边形取边框最近边交点。
3. 连接线不得穿过任何节点框；跨层连接使用专用通道，避免穿过同层节点。
4. 线段端点不能落在文字 bbox 内；需要文字标注时使用下方标签规则。
5. `path` 只能使用 `M/L/H/V/Z` 与必要的 `C/Q/A` 曲线；所有坐标取整。
6. 标记为 `data-role="connection"` 的 path 即使 bbox 小于 32×32 也必须识别为连接线；否则小图标路径不要设置该属性。

## 4. 连接线标签

标签放在线段中点上方 10px：

```xml
<rect x="150" y="138" width="56" height="16" rx="3" fill="#FFFFFF" opacity="0.85"/>
<text x="178" y="146" text-anchor="middle" font-family="Inter, PingFang SC, sans-serif" font-size="11" fill="#475569" dominant-baseline="central">同步调用</text>
```

- 先画背景垫 `<rect height="16" rx="3">`，再画 11px 文字。
- 背景垫中心必须和文字中心对齐；x 与 y 方向偏差不得超过 6px。
- 背景垫高度不超过 20px，且与文字 bbox 相交，会被校验脚本识别为标签垫；标签垫不参与形状重叠与连接线穿越检测。
- 背景垫填充色用当前风格图例背景色或白色，透明度不高于 0.85 到 1.0；文字色使用当前风格文字次色。
- 标签 bbox 不得与连接线相交；如果线段经过文字区域，需要抬高文字或让背景垫完全遮住线段后再调整位置，使文字本身落在连接线上方。

## 5. 渲染顺序

固定的分层顺序为：`defs → background → containers → nodes → labels → connections → legend`。

连接线必须最后渲染；所有连接线元素的文档顺序应晚于全部非图例、非标签垫的形状。图例追加在连接线之后，且图例内样本线不参与连接线穿越检测。
