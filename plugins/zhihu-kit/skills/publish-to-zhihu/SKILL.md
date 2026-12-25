---
name: publish-to-zhihu
description: 把博客文章适配为知乎版 Markdown，按知乎发布规范运行 lint，可选配图与封面，并经用户确认后用 ego-browser 发布或更新知乎文章、上传封面并校验结果。当用户要求把文章发布到知乎、生成知乎版、更新知乎文章或设置封面时使用。
---

# 将文章发布为知乎版

把 `wang-blogs/docs/ai/<slug>.md` 或 `projects/Blog/<name>.md` 适配为知乎版 Markdown，先通过 `zhihu_lint.py` 检查，再按需配图与制作封面，最后经用户明确确认后用 ego-browser 发布或更新，并校验公开页结果。

## 输入参数

| 参数 | 说明 |
|---|---|
| `<slug>` 或 `<path>` | 来源文章；优先匹配 `wang-blogs/docs/ai/<slug>.md`，其次匹配知识库 `projects/Blog/<slug>.md` |
| `--draft-only` | 只生成或更新知乎版草稿并运行 lint，不操作浏览器 |
| `--update <文章 URL 或 ID>` | 更新已发布文章，编辑入口为 `https://zhuanlan.zhihu.com/p/<id>/edit` |
| `--no-cover` | 跳过封面制作 |
| `--no-diagram` | 跳过新增正文配图 |
| `--wiki <path>` | 指定知识库根目录；默认按 `OBSIDIAN_VAULT` 或当前目录解析 |

来源不明确或存在多个候选时先让用户选择，不自行挑选。

## 工作流程

### 1. 确认来源、目标与发布动作

1. 读取来源文章与知识库中的 `projects/Blog/知乎发布规范.md`；规范与本文冲突时以规范为准，规范不存在时按本文规则执行。
2. 确认草稿输出路径为 `<wiki>/projects/Blog/<slug>-zhihu.md`；已存在时在原文上更新，保留仍有效的内容。
3. 确认是首次发布还是更新已有文章、是否需要配图与封面、是否只生成草稿。对外发布、更新或更换封面前必须展示变更摘要并取得用户明确确认。
4. 不修改 `wang-blogs` 来源文章，除非用户明确要求。

### 2. 生成知乎版草稿

保持技术事实、版本口径、API 名称与代码可复现性不变，不编造未核实内容。按知乎发布规范做平台适配：

| 项目 | 要求 |
|---|---|
| 文件头 | 不使用 YAML frontmatter；H1 为正文第一行 |
| 主题与导读 | H1 后接 `> 主题：...`，首个二级标题前放导读表格，至少包含「适合读者」「读完可获得」两行，可加「版本说明」 |
| 章节 | 沿用来源文章骨架与编号：`## 一、...` 连续编号，`### 1.1 ...` 与所属章节匹配，最后一个编号章节为 `## N、小结` |
| 尾部 | 可选 `## 延伸阅读`（系列预告），可选 `## 参考资料`（公开链接）；顺序为 小结 → 延伸阅读 → 参考资料 |
| 链接 | 只保留公开 URL；站内 `/ai/<slug>` 与本地文档链接改为纯文本或公开地址；删除 `[[...]]` 语法与个人知识库引用 |
| 文风 | 零加粗、零 emoji、不用第二人称、不用「首先/其次/综上所述/值得注意/赋能/强大/颠覆」套话；正文成段，对比用表格，术语首次出现中文加英文原文 |
| 代码 | 代码块标注语言，JSON 不写注释，写明框架版本；示例脚本中的提示语与拒绝原因使用英文 |
| 图片 | 本地图片放 `projects/Blog/assets/`，正文写成 `![替代文本](assets/<name>.png)`，下一段写 `图 N：...` 图注并按顺序编号 |
| 边界 | 不写内部组织、项目、客户名称、内网 URL、内部路径或非公开数据 |

### 3. 运行 lint 并修复

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/zhihu_lint.py" "<wiki>/projects/Blog/<slug>-zhihu.md"
```

若 `${CLAUDE_PLUGIN_ROOT}` 不可用，改用本插件目录下的 `scripts/zhihu_lint.py`。

通过标准：0 个 ERROR。WARNING 应修复，或在汇报中逐条说明保留原因（如自定义图注编号不连续）。`--draft-only` 在此结束并汇报草稿路径与 lint 结果。

### 4. 配图（可选，`--no-diagram` 跳过）

需要执行链路或架构图时，用 `arch-svg:draw` 生成 SVG（推荐 `--style outline-blueprint --layout layered`），输出到 `<wiki>/projects/Blog/assets/<slug>-<name>.svg`，再导出白底 PNG：

```bash
rsvg-convert -w <width> -h <height> -b white "<svg>" -o "<png>"
```

PNG 建议宽度不小于 1440px、高度按 viewBox 等比换算。随后在正文目标位置插入 `![...](assets/...)` 与 `图 N：...` 图注，并重新运行 lint。已有可用配图时直接复用，不重复生成。

### 5. 制作封面（默认执行，`--no-cover` 跳过）

调用 `zhihu-cover` 技能，输出 `<wiki>/projects/Blog/assets/<slug>-cover.html` 与 `<slug>-cover.png`，确认 `window.__coverCheck()` 通过且 `check_cover.py` 为 0 ERROR。封面不在正文 Markdown 中引用。

### 6. 发布或更新（必须用户明确确认后）

开始浏览器操作前加载 `ego-browser` 技能并遵循其指南：使用任务空间、按已知条件等待、不使用 Playwright API、不用 `waitForTimeout()` 轮询；遇到登录、扫码、local network access 权限提示或用户接管时交给用户处理，不猜凭证、不绕过；任务完成后在新一轮调用 `task.finish({ keep: [] })`，已结束的任务空间不私自重试。

#### 6.1 准备导入文件

知乎编辑器有独立标题框，导入的 Markdown 不应包含一级标题。生成临时导入副本：

- 去掉第一行 H1 与紧随其后的空行。
- 移除本地图片行 `![...](assets/...)` 及其图注段落，记录每张图片在正文中的前后段落位置；正文导入后再按 6.3 手动插入图片与图注。
- 不修改正式草稿文件。

记录草稿中表格数、代码块数、图片数与图注，供导入后与发布后核对。

#### 6.2 新文章导入与设置

1. 打开 `https://zhuanlan.zhihu.com/write`，等待工具栏「导入」与标题输入框 `textarea[placeholder*="请输入标题"]` 出现；未登录时请用户完成登录。
2. 在标题框填写文章标题。
3. 点击「导入」→「导入文档」，在弹层内给 `input[type=file][accept*=".markdown"]` 设置临时导入副本。不要给编辑器中较早的通用 `input[type=file]` 传文件，否则会进入「直答知识库」文件上传弹窗。
4. 等待正文 `[contenteditable="true"]` 出现内容，核对表格数与代码块数与草稿一致。
5. 话题：检查自动推荐话题，删除不准确标签，通过「文章话题」搜索并添加与文章匹配的话题（如「人工智能」「智能体」），最终以页面显示的标签为准。

#### 6.3 插入本地图片与图注

1. 在正文中找到图片原位置对应的段落块，点击该块并使用 DOM Range 把光标放到块最后一个文本节点末尾，再按 `Enter` 创建空段落。不要依赖 `End` 后直接 `Enter`，Draft.js 会在视觉行尾拆段。
2. 保持光标在空段落内，点击工具栏「图片」，在弹层给 `input[type=file][accept="image/*"]` 设置本地 PNG，等待上传完成后点击「插入图片」。
3. 等待图片块出现并加载完成；点击 `figcaption` 使其变为 `TEXTAREA`，粘贴 `图 N：...` 图注，再点击正文其他位置失焦提交。
4. 逐张插入后核对编辑器内图片数、图注数与草稿一致，表格数与代码块数未变化。

#### 6.4 封面

需要上传或更换封面时按 `zhihu-cover` 技能的「上传并设为知乎封面」步骤操作：编辑页 `input.UploadPicture-input` 上传 PNG，确认预览 `img[alt="封面图"]` 的 natural 尺寸为 1200×800；更换旧封面时若同页上传不生效，刷新 `/edit` 后重试。

#### 6.5 更新已有文章

1. 打开 `https://zhuanlan.zhihu.com/p/<id>/edit`，等待 `[contenteditable="true"]` 正文加载。
2. 按需修改标题、正文、图片或话题；仅替换指定内容时保留其他段落不变。
3. 点击「更新」保存，等待跳回文章页后再校验，避免导航瞬间读取 DOM 得到空值。

#### 6.6 发布或保存

新文章在发布设置确认后点击「发布」；更新文章点击「更新」。发布动作前再次向用户确认标题、话题与可见范围（若页面提供该设置）。

### 7. 发布后校验

在公开文章页（去掉 `?just_published=1` 查询参数）等待 `.Post-RichText` 加载后核对：

| 检查项 | 通过标准 |
|---|---|
| 标题与地址 | 标题与草稿一致；地址为 `https://zhuanlan.zhihu.com/p/<id>` |
| 表格与代码块 | `.Post-RichText table` 数量等于草稿表格数；`pre` 数量等于草稿代码块数 |
| 图片与图注 | 滚动到图片使其懒加载后，`.Post-RichText figure img` 均 `complete=true` 且 `naturalWidth > 0`；`figcaption` 数量与图注文本完整 |
| 话题 | 页面显示的话题与设置一致 |
| 封面 | 上传或更换封面后，`meta[property="og:image"]` 的图片 hash 已更新为新封面 |
| 更新时间 | 更新文章后页面显示新的编辑时间，正文数量与更新前一致 |

任一项不符时报告实际差异与所在步骤，不声称发布成功。

## 已知问题与处理

| 场景 | 处理 |
|---|---|
| 导入 Markdown | 只给弹层内的 `input[type=file][accept*=".markdown"]` 设置文件；通用文件 input 会走直答知识库上传 |
| Draft.js 段落定位 | 用 DOM Range 定位到块最后文本节点末尾再按 `Enter`；必要时用更精确的选择器 `div.Editable-unstyled[data-offset-key="..."]` 保证唯一匹配 |
| 图注提交 | `figcaption` 点击后变 textarea，粘贴后需点击正文其他位置失焦 |
| 更换封面 | 删除旧封面后刷新 `/edit` 再上传；上传后核对 `img[alt="封面图"]` natural 尺寸 |
| 导航瞬间读取 | 点击「更新」后等待新页面 `.Post-RichText` 出现再读取 |
| local network access 权限提示 | 请用户处理提示后按 ego-browser 指南继续；不记录任何凭证 |
| 自动推荐话题不准确 | 删除不准确标签后手动搜索添加，不保留无关话题 |

## 汇报

汇报草稿路径、lint 结果、配图与封面文件路径、文章 URL/ID、标题、话题与各项校验结果。不执行 git commit / push，不记录 Cookie、token、手机号或验证码。
