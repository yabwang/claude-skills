---
description: 触发 Obsidian Remotely Save 与 OSS 的双向同步（含 dry-run）
---

通过 Obsidian Advanced URI 触发 llm-wiki 知识库的 Remotely Save 同步。库路径按 `--wiki <path>` > 环境变量 `LLM_WIKI_PATH` > 默认 `~/IdeaProjects/llm-wiki` 解析。

1. 检查插件：

   ```bash
   VAULT="${LLM_WIKI_PATH:-$HOME/IdeaProjects/llm-wiki}"
   ls "$VAULT/.obsidian/plugins/" | grep -E '^(remotely-save|obsidian-advanced-uri)$'
   ```

   - 缺少 `obsidian-advanced-uri` 或 `remotely-save`：提示用户在 Obsidian 设置中安装并启用，不要硬跑同步（缺少 Advanced URI 时 `obsidian://advanced-uri` 会被 Obsidian 判为未知 URI，终端不会报错）。
   - Obsidian 未运行时先打开库：`pgrep -x Obsidian >/dev/null || open -a Obsidian "$VAULT"`，等插件加载完成再触发。

2. 触发同步（冒号必须写成 `%3A`）：

   ```bash
   open "obsidian://advanced-uri?commandid=remotely-save%3Astart-sync"
   ```

   只预览（dry-run）：

   ```bash
   open "obsidian://advanced-uri?commandid=remotely-save%3Astart-sync-dry-run"
   ```

3. 成功标准：终端只能确认 URI 已投递，拿不到同步结果；让用户看 Obsidian 的通知或右下角状态栏确认，不要宣称「同步完成」。

4. 注意：
   - 不要用 ossutil 或 rclone 直传 OSS，会破坏 Remotely Save 状态库
   - `obsidian://remotely-save` 只用于扫码导入配置，不能触发同步
   - 同步方向与忽略规则以 Remotely Save 设置为准
