---
name: zhihu-cover
description: 为知乎文章生成 1200×800 封面并校验。使用插件参数化 HTML 模板，按主题选择配色与右侧视觉，用 ego-browser 渲染截图，调用 window.__coverCheck() 检查安全区与溢出，再用 check_cover.py 校验 PNG 尺寸。当用户要求生成知乎封面、文章封面、制作封面图或更换知乎封面时使用。
---

# 知乎文章封面生成

用参数化 HTML 模板生成 1200×800（3:2）封面，渲染前做确定性布局自检，渲染后校验 PNG 尺寸与占位符。视觉创意按文章主题定制，尺寸、安全区与校验流程保持一致。

## 输入与输出约定

| 项 | 约定 |
|---|---|
| 画布 | 1200×800，3:2；兼容知乎编辑页 3:2 预览与 16:9 信息流居中裁切 |
| 安全区 | 重要内容位于 x 64–1136、y 90–710，上下各留至少 90px |
| 默认输出 | `<wiki>/projects/Blog/assets/<slug>-cover.html` 与 `<slug>-cover.png`；`<wiki>` 按 `OBSIDIAN_VAULT` 或当前知识库根目录解析 |
| 配色主题 | `blue`（默认）、`emerald`、`violet`；通过 `body[data-theme]` 切换 |
| 覆盖策略 | 目标文件已存在且用户未明确要求重新生成时，先确认是否覆盖 |
| 文案边界 | 封面只放可公开信息，不写内部项目、路径、未发布计划或敏感数据 |

缺少标题、徽章、副标题等关键文案时，根据文章标题与核心观点给出一版草案并请用户确认；不要在未确认时生成最终封面。

## 工作流程

### 1. 读取模板并填充槽位

读取 `${CLAUDE_PLUGIN_ROOT}/templates/cover.html`（若不可用，改用本插件目录下的 `templates/cover.html`），复制到目标 HTML 后替换全部占位符。

| 槽位 | 内容 | 建议长度 |
|---|---|---|
| `TITLE` | 页面标题（仅 `<title>`，不显示） | 文章标题 |
| `BADGE` | 顶部胶囊徽章，如主题标签或系列名 | ≤ 18 个汉字 |
| `TITLE_LINE_1` / `TITLE_LINE_2` | 两行主标题 | 每行 ≤ 7 个汉字等效宽度（约 640px） |
| `SUBTITLE` | 副标题 | ≤ 18 个汉字 |
| `TAGLINE` | 底部标语 | ≤ 28 个汉字 |
| `CHIP_1` / `CHIP_2` / `CHIP_3` | 右侧状态标签，可删减为 1–3 个 | 每个 ≤ 5 个汉字 |

填充要求：

- 需要高亮的标题词用 `<span class="hl">...</span>` 包裹；副标题分隔符可用 `<span class="sep">×</span>`；标语强调词可用 `<b>...</b>`。
- 不需要标签时删除对应 `.chip` 节点；三个都不需要时删除整个 `.chips`。
- 右侧视觉默认是抽象堆叠层装饰。按文章主题替换 `.visual__art` 内的内联 SVG 时，保持约 340×380 的视区，只使用主题 CSS 变量取色，不引入外部图片、脚本、字体或 iframe；不需要时删除 `.visual__art`。保留 `.visual` 上的 `data-safe` 标记。
- 不修改 `data-safe`、`data-fit` 标记与 `<script>` 中的 `window.__coverCheck()` 逻辑，不放宽检查阈值。文案过长时优先精简文案；确需调整字号时只改主题 CSS 中的字号与间距，直到自检通过。
- 封面不使用 emoji；不新增硬编码颜色，统一使用主题变量。
- 替换完成后确认没有遗留 `{{...}}` 占位符。

### 2. 用 ego-browser 渲染并执行布局自检

先加载 `ego-browser` 技能并遵循其任务空间、等待与结束规则；不使用 Playwright API，不使用 `waitForTimeout()` 轮询。

1. 创建任务空间 `zhihu-cover-<slug>`，在 `p1` 打开生成的 HTML 文件（`file://` 绝对路径）。
2. 通过 `page.cdp("Emulation.setDeviceMetricsOverride", { width: 1200, height: 800, deviceScaleFactor: 1, mobile: false })` 固定视口。
3. 等待字体就绪：`await page.waitForFunction(() => document.fonts && document.fonts.status === "loaded", undefined, { timeout: 5000 })`；超时可忽略，继续执行自检。
4. 调用 `const check = await page.evaluate(() => window.__coverCheck())`，要求 `check.ok === true`。
5. `check.ok` 为 false 时，按返回项修正并重新加载复检，不得直接截图交付：
   - `viewportOk=false`：视口未设为 1200×800。
   - `unresolvedTokens` 非空：仍有未替换占位符。
   - `fitViolations` 非空：文字或容器横向溢出，精简文案或调整字号。
   - `safeViolations` 非空：内容超出安全区。
   - `overlapViolations` 非空：内容块互相重叠。
6. 自检通过后 `await page.screenshot({ path: "<png 绝对路径>" })`。
7. 若截图超时且页面仍能响应 JavaScript，按 ego-browser 指南在当前任务空间用 `task.newPage()` 新开标签页，重新打开 HTML、设置视口、等待字体后截图，最多重试一次；完成后关闭该标签页。
8. 在新一轮中打开同一任务空间并调用 `task.finish({ keep: [] })` 结束目标。遇到用户接管、权限提示或登录要求时按 ego-browser 指南处理，不猜凭证、不绕过、不私自重试已结束的任务空间。

### 3. 校验 PNG 与视觉自审

执行：

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/check_cover.py" "<png>" --html "<html>"
```

若 `${CLAUDE_PLUGIN_ROOT}` 不可用，改用本插件目录下的 `scripts/check_cover.py`。

通过标准：0 个 ERROR，输出显示 1200×800。WARN 需确认原因（如 HTML 缺少 `data-safe`/`data-fit` 标记时说明无法做布局自检）。随后用 Read 查看 PNG，确认文字清晰、无裁切、无重叠、配色对比度足够、右侧视觉与主题相关。

### 4. 可选：上传并设为知乎封面

仅在用户明确确认后执行，且必须先加载 `ego-browser` 技能。

1. 打开 `https://zhuanlan.zhihu.com/p/<id>/edit`，等待 `[contenteditable="true"]` 正文与封面区域加载。
2. 已有封面时先 `scrollIntoView` 并 hover `img[alt="封面图"]` 显示「更换」「删除」按钮。
3. 更换已有封面时，删除旧封面后若同页再次上传不生效，先刷新 `/edit` 页面再上传新文件。
4. 给 `input.UploadPicture-input` 设置 1200×800 PNG（`.jpeg/.jpg/.png`），确认编辑页预览 `img[alt="封面图"]` 的 `naturalWidth/naturalHeight` 为 1200×800。
5. 点击「更新」保存并等待跳回文章页；读取公开页 `meta[property="og:image"]`，确认图片 hash 已更新为新封面；核对正文 `table`/`pre`/`figcaption` 数量与更新前一致，记录编辑时间。
6. 页面选择器失效时改用 snapshot 按可见文案定位；不要假定固定 class 永远有效。

## 汇报

汇报 HTML 与 PNG 路径、所用主题、`__coverCheck()` 结果、`check_cover.py` 结果；如执行了上传，补充文章 URL、`og:image` 校验结果与正文数量核对结果。不执行 git commit / push。
