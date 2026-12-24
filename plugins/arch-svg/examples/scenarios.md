# 示例与验收场景

参考输出：[card-enterprise-architecture.svg](./card-enterprise-architecture.svg)。该文件用 `validate-svg.py` 校验时应为 0 ERROR、0 WARNING。

## 场景 1：控制面与数据面

命令要点：控制面并列若干管理组件，只登记与下发；数据面按浏览器 → 负载均衡 → Web/BFF → RPC 客户端 → 本机节点逐跳请求；被替换的一环用加粗描边和图例说明。

```text
/arch-svg:draw 控制面与数据面架构：控制面并列注册中心、配置中心和发布平台，只做登记与下发；数据面按浏览器、负载均衡、Web 网关、RPC 客户端、本机节点逐跳请求，被替换的一环用加粗描边标注。--style outline-blueprint --out ./control-data.svg
```

验收标准：

1. 上下分组清晰，控制面组件之间没有调用箭头。
2. 数据面 5 个节点、4 条有向边、无跳步。
3. 加粗边对应“被替换节点”，图例语义正确，不能标成“健康”。
4. 校验脚本 0 ERROR。

## 场景 2：多渠道客服

命令要点：阶段容器包括进线 → 机器自助 → 一线人工 → 二线专员 → 外部合作方；IM 与电话两行；实心、浅描边、虚线框分别表示不同范围。

```text
/arch-svg:draw 多渠道客服流程：进线、机器自助、一线人工、二线专员、外部合作方五个阶段，IM 与电话两行；虚线节点框标“建设中”，直联走上方、回复走下方。--style editorial-ink --layout flow --out ./customer-service.svg
```

验收标准：

1. IM 和电话两行不串线。
2. 直联走上通道、回复走下通道，联系与反馈箭头方向相反。
3. 连线不穿过第三方节点。
4. 虚线节点框只表示“建设中”，不表示异步。
5. 校验脚本 0 ERROR。

## 场景 3：换肤回归

描述不变，交换三条命令的 `--style`：

```text
/arch-svg:draw 同上描述 --style card-enterprise --out ./skin-card.svg
/arch-svg:draw 同上描述 --style editorial-ink --out ./skin-ink.svg
/arch-svg:draw 同上描述 --style outline-blueprint --out ./skin-outline.svg
```

验收标准：

1. 三份 SVG 的节点、分组、边起止点、图例语义完全一致。
2. 每份 SVG 都通过校验脚本，0 ERROR。
3. 渲染图文字可读、连线无遮挡。

## 场景 4：已有文件覆盖保护

```text
/arch-svg:draw 画一张订单服务架构图，--out ./existing.svg
```

当 `./existing.svg` 已存在时，命令必须先用 AskUserQuestion 询问是否覆盖；用户未确认时停止，不写入文件。
