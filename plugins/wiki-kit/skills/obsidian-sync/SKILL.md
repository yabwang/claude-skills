---
name: obsidian-sync
description: 触发 Obsidian Remotely Save 同步（推/拉阿里云 OSS）。当用户要求「同步知识库 / sync obsidian / 推送到 OSS」，或刚往 Obsidian 库写完文档需要上传时使用。库路径通过 --wiki、OBSIDIAN_VAULT（兼容 LLM_WIKI_PATH）或自动探测解析，不写死绝对路径。
---

# Obsidian Sync（Remotely Save）

通过 Obsidian Advanced URI 触发 Remotely Save，与 OSS 双向同步。

## 解析库路径

优先级：`--wiki <path>` > 环境变量 `OBSIDIAN_VAULT`（兼容 `LLM_WIKI_PATH`）> 当前目录向上查找 > Obsidian vault 注册表（macOS）> 常见候选目录。

```bash
VAULT="$(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/resolve_wiki.py")"
```

- `${CLAUDE_PLUGIN_ROOT}` 不可用时，改用本技能所在插件的 `scripts/resolve_wiki.py`
- 用户显式给出库路径时，加 `--wiki "<路径>"` 参数
- 解析失败（非零退出码）时按脚本提示报告并停止，不要猜测路径

## 前置条件

- 已启用社区插件：Remotely Save + Advanced URI
- 检查：

```bash
ls "$VAULT/.obsidian/plugins/" | grep -E '^(remotely-save|obsidian-advanced-uri)$'
```

- 缺 Advanced URI 时提示用户在 Obsidian 设置中安装并启用，不要硬跑同步；缺少该插件时 `obsidian://advanced-uri` 会被 Obsidian 判为未知 URI，不会报错到终端
- Obsidian 未运行时先打开库，等插件加载完再触发：

```bash
pgrep -x Obsidian >/dev/null || open -a Obsidian "$VAULT"
```

## 触发同步

```bash
open "obsidian://advanced-uri?commandid=remotely-save%3Astart-sync"
```

- `:` 必须写成 `%3A`
- 异步：只触发，等 Obsidian Notice / 状态栏确认

## dry-run（只预览）

```bash
open "obsidian://advanced-uri?commandid=remotely-save%3Astart-sync-dry-run"
```

## 成功标准

- 终端只能确认 URI 已投递，拿不到同步结果
- 让用户看 Obsidian 的通知或右下角状态栏，不要宣称「同步完成」

## 注意

- 不要用 ossutil / rclone 直传 OSS，会破坏 Remotely Save 状态库
- `obsidian://remotely-save` 只用于扫码导入配置，不能触发同步
- 同步方向为双向（bidirectional），冲突策略 keep_newer；忽略规则以各机器 Remotely Save 设置为准（个人电脑不设忽略列表、全库参与同步；其他机器按各自设置排除本地目录）
