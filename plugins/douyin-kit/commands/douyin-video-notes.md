---
description: 把抖音视频转为带时间戳口播逐字稿的 Markdown 笔记
argument-hint: <视频链接或作品ID> [--out-dir 目录]
---

使用 douyin-kit 的 `douyin-video-notes` 技能处理：$ARGUMENTS

读取 `${CLAUDE_PLUGIN_ROOT}/skills/douyin-video-notes/SKILL.md`，按其流程检查依赖、用 ego-browser 取页面与媒体地址、本地 mlx-whisper 转写并生成 Markdown 笔记。
