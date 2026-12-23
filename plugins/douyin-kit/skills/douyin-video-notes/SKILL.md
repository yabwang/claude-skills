---
name: douyin-video-notes
description: 把单条抖音视频转成带时间戳口播逐字稿的 Markdown 笔记：ego-browser 打开视频页并捕获媒体地址，ffmpeg 抽音频，本地 mlx-whisper 转写，解析文案与章节要点。当用户给出抖音分享链接或作品 ID，要求转文字、生成视频笔记、提取口播逐字稿时使用。
---

# 抖音视频笔记（douyin-video-notes）

把一条抖音视频整理成 Markdown 笔记：页面文案、发布时间、互动数据、平台章节要点、带时间戳的本地 ASR 口播逐字稿。默认输出到 `<out-dir>/<标题>.md`，`--out-dir` 默认 `douyin/videos`。

## 输入参数

`$ARGUMENTS` 支持：

| 参数 | 说明 |
|---|---|
| `<视频链接或作品ID>` | 必填，支持分享文案、`douyin.com/video/<id>` 链接或纯数字 ID |
| `--out-dir <path>` | 笔记输出目录，默认 `douyin/videos` |
| `--model <repo-or-path>` | mlx-whisper 模型，默认 `mlx-community/whisper-large-v3-turbo` |
| `--date YYYY-MM-DD` | 笔记日期标签，默认当天 |
| `--force` | 已存在同名笔记时覆盖 |
| `--keep-workdir` | 保留临时目录（视频、音频、转写 JSON）便于排查 |

## 前置检查

需要本机具备：

| 依赖 | 检查方式 | 说明 |
|---|---|---|
| ego-browser | `command -v ego-browser` | 打开抖音视频页并经 CDP 捕获 `aweme/detail` 响应 |
| ffmpeg | `command -v ffmpeg` | 抽取 16 kHz 单声道 WAV |
| mlx_whisper | `command -v mlx_whisper` | 本地语音转写，Python 需 3.11+（uv 工具安装） |
| 模型缓存 | `ls ~/.cache/huggingface/hub/models--mlx-community--whisper-large-v3-turbo` | 存在时脚本自动设置 `HF_HUB_OFFLINE=1`，避免下载卡住 |

缺依赖时先说明并给出安装命令，不要静默跳过转写：

```bash
brew install ffmpeg
UV_DEFAULT_INDEX=https://pypi.tuna.tsinghua.edu.cn/simple uv tool install mlx-whisper --python 3.13
```

## 执行

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/douyin_video_note.py" "<链接或ID>" --out-dir douyin/videos
```

`${CLAUDE_PLUGIN_ROOT}` 不可用时，改用本技能所在插件目录下的 `scripts/douyin_video_note.py`。

脚本内部流程：

1. 从输入解析 15–25 位作品 ID。
2. 用 `ego-browser nodejs` 打开 `https://www.douyin.com/video/<id>`：先等到页面出现「发布时间」，再启用 CDP `Network.enable` 并 reload，从 `page.events()` 捕获 `/aweme/v1/web/aweme/detail/` 响应，用 `Network.getResponseBody` 读取 `aweme_detail`（标题、文案、作者、统计、`video.play_addr.url_list`、时长）与页面文本。
3. 用带 Referer 的请求下载 `play_addr.url_list[0]` 到临时目录。
4. `ffmpeg` 抽取 16 kHz 单声道 WAV。
5. `mlx_whisper` 以词级时间戳转写（`--word-timestamps True`），按句切分，按 `config/douyin-kit.json` 的 `replacements` 校正术语、`punctuation` 规范标点。
6. 从页面文本解析「章节要点」总览与时间点表格；用 `templates/video-note.md.tpl` 生成笔记。
7. 默认删除临时目录；输出 JSON 摘要（`path`、`title`、`transcript_sentences`、`chapters`、`model`）。

## 生成后的核对

1. 读一遍新笔记的逐字稿，对照文案/章节要点修正明显 ASR 错字或专有名词（如 Stageshow、Remotion、Codex、Claude、RAG、MCP），把通用校正写回 `config/douyin-kit.json` 的 `replacements`。
2. 页面有评论区问答且用户需要时，可从 `--keep-workdir` 保留的 `capture.json` 中 `page.text` 摘取补充「评论区问答」章节；没有就不硬编。
3. 若笔记放在知识库 `douyin/videos/`，检查 `douyin/抖音收藏夹-*.md` 是否已有该作品链接，必要时重跑 `douyin-favorites` 让它自动补 `详情笔记` 链接。
4. 汇报笔记路径、时长、逐字稿句数与章节数；不要把全文贴进回复。

## 注意事项

- 仅用于个人学习与归档，不批量搬运或二次发布他人作品。
- 批量处理时逐条串行，页面之间留间隔，避免触发风控或验证码；遇到验证码/登录墙停止并告知用户。
- 页面加载可能较慢，先等到 `document.body.innerText` 出现「发布时间」再取媒体；不要用 `page.fetch` 重放已签名的 `aweme/detail` URL（会返回 HTML）。
- 同名笔记默认不覆盖；需要覆盖时显式传 `--force`。
- 不自动执行 git commit / push。
