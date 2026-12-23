#!/usr/bin/env python3
"""把单条抖音视频转成带时间戳口播逐字稿的 Markdown 笔记。

流程：
1. ego-browser 打开视频页，通过 CDP 捕获 aweme/detail 响应，取得元数据与播放地址
2. 下载 MP4，ffmpeg 抽 16 kHz 单声道 WAV
3. 本地 mlx-whisper 转写（词级时间戳），按句切分并做术语/标点规范化
4. 解析页面「章节要点」，用模板生成 Markdown 笔记

用法：
  python3 douyin_video_note.py <video-url-or-id> [--out-dir douyin/videos] [--model ...] [--force]
"""

import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request

from douyin_common import emit, fail, load_config, read_template


class ScriptError(Exception):
    def __init__(self, code, **details):
        super().__init__(code)
        self.code = code
        self.details = details


def find_command(name):
    path = shutil.which(name)
    if path:
        return path
    local_bin = os.path.expanduser(os.path.join("~/.local/bin", name))
    if os.path.isfile(local_bin) and os.access(local_bin, os.X_OK):
        return local_bin
    return None


def parse_video_id(source):
    match = re.search(r"\d{15,25}", source or "")
    if not match:
        raise ScriptError("invalid_video_id", source=source)
    return match.group(0)


def clean_inline(text):
    return " ".join((text or "").split())


def format_clock(seconds):
    seconds = max(0, int(float(seconds or 0)))
    return "{:02d}:{:02d}".format(seconds // 60, seconds % 60)


def format_duration(ms):
    total = max(0, int(round(float(ms or 0) / 1000.0)))
    hours, rem = divmod(total, 3600)
    minutes, seconds = divmod(rem, 60)
    if hours:
        return "{:02d}:{:02d}:{:02d}".format(hours, minutes, seconds)
    return "{:02d}:{:02d}".format(minutes, seconds)


def format_timestamp(timestamp, offset_hours):
    if not timestamp:
        return ""
    tz = datetime.timezone(datetime.timedelta(hours=offset_hours))
    return datetime.datetime.fromtimestamp(int(timestamp), tz).strftime("%Y-%m-%d %H:%M")


def human_count(value, suffix):
    try:
        number = int(value or 0)
    except (TypeError, ValueError):
        number = 0
    if number >= 10000:
        text = "{:.1f}".format(number / 10000.0).rstrip("0").rstrip(".")
        return text + suffix
    return str(number)


def parse_page_meta(page_text, desc, cfg):
    markers = cfg["markers"]
    labels = cfg["labels"]
    lines = [line.strip() for line in (page_text or "").splitlines()]

    publish_time = ""
    publish_marker = markers["publish_time"]
    for line in lines:
        if line.startswith(publish_marker):
            value = line[len(publish_marker) :].lstrip(":： ").strip()
            if value:
                publish_time = value
                break

    chapter_marker = markers["chapters"]
    time_re = re.compile(r"^\d{1,2}:\d{2}$")
    start_idx = None
    for idx, line in enumerate(lines):
        if line == chapter_marker or line.startswith(chapter_marker):
            window = lines[idx + 1 : idx + 80]
            if any(time_re.match(item.strip()) for item in window):
                start_idx = idx
                break

    summary = ""
    chapters = []
    if start_idx is not None:
        desc_first = ""
        if desc and desc.strip():
            for line in desc.strip().splitlines():
                if line.strip():
                    desc_first = line.strip()
                    break
        segment = []
        for line in lines[start_idx + 1 :]:
            if desc_first and (
                line == desc_first
                or (len(desc_first) >= 8 and line.startswith(desc_first[:20]))
            ):
                break
            if line == chapter_marker:
                continue
            segment.append(line)

        pending = []
        current = None
        pos = 0
        while pos < len(segment):
            line = segment[pos].strip()
            if time_re.match(line):
                if current is not None:
                    chapters.append(current)
                cursor = pos + 1
                while cursor < len(segment) and not segment[cursor].strip():
                    cursor += 1
                title = ""
                if cursor < len(segment) and not time_re.match(segment[cursor].strip()):
                    title = segment[cursor].strip()
                    cursor += 1
                point_lines = []
                while cursor < len(segment) and not time_re.match(
                    segment[cursor].strip()
                ):
                    if segment[cursor].strip():
                        point_lines.append(segment[cursor].strip())
                    cursor += 1
                point = " ".join(point_lines).strip() or labels["empty_point"]
                current = {"time": line, "title": title, "point": point}
                pos = cursor
            else:
                if current is None and line:
                    pending.append(line)
                pos += 1
        if current is not None:
            chapters.append(current)
        summary = " ".join(pending).strip()

    return publish_time, summary, chapters


def sanitize_text(text, cfg):
    transcript_cfg = cfg["transcript"]
    for source, target in (transcript_cfg.get("replacements") or {}).items():
        text = text.replace(source, target)
    for source, target in (transcript_cfg.get("punctuation") or {}).items():
        text = text.replace(source, target)
    return text.strip()


def parse_transcript(payload, cfg):
    endings = cfg["transcript"].get("sentence_endings") or ["。", "！", "？", "!", "?"]
    words = []
    for segment in payload.get("segments") or []:
        words.extend(segment.get("words") or [])

    if not words:
        sentences = []
        for segment in payload.get("segments") or []:
            text = sanitize_text((segment.get("text") or "").strip(), cfg)
            if text:
                sentences.append(
                    {"time": format_clock(segment.get("start") or 0), "text": text}
                )
        return sentences

    sentences = []
    buffer = []
    start = None
    for word in words:
        token = word.get("word") or ""
        if start is None:
            start = float(word.get("start") or 0)
        buffer.append(token)
        if any(ch in token for ch in endings):
            text = sanitize_text("".join(buffer).strip(), cfg)
            if text:
                sentences.append({"time": format_clock(start), "text": text})
            buffer = []
            start = None
    if buffer:
        text = sanitize_text("".join(buffer).strip(), cfg)
        if text and start is not None:
            sentences.append({"time": format_clock(start), "text": text})
    return sentences


def capture_with_ego(video_id, workdir, cfg):
    ego = find_command("ego-browser")
    if not ego:
        raise ScriptError("missing_command", command="ego-browser")
    capture_path = os.path.join(workdir, "capture.json")
    script = read_template("ego_capture_video.js.tpl")
    replacements = {
        "__TASK_NAME__": "douyin video {}".format(video_id),
        "__VIDEO_ID__": video_id,
        "__VIDEO_URL__": "https://www.douyin.com/video/{}".format(video_id),
        "__PUBLISH_MARKER__": cfg["markers"]["publish_time"],
        "__OUTPUT_PATH__": capture_path,
    }
    for placeholder, value in replacements.items():
        script = script.replace(placeholder, json.dumps(value, ensure_ascii=False))

    proc = subprocess.run(
        [ego, "nodejs"],
        input=script,
        capture_output=True,
        text=True,
        timeout=180,
    )
    if not os.path.exists(capture_path):
        tail = (proc.stderr or proc.stdout or "")[-500:]
        raise ScriptError("ego_capture_failed", returncode=proc.returncode, tail=tail)
    try:
        with open(capture_path, encoding="utf-8") as handle:
            captured = json.load(handle)
    except (OSError, ValueError) as exc:
        raise ScriptError("invalid_capture_json", message=str(exc))
    if not captured.get("ok"):
        raise ScriptError(
            str(captured.get("error") or "ego_capture_failed"),
            detail_error=captured.get("detail_error"),
            returncode=proc.returncode,
        )
    return captured


def download_media(url, dest, cfg, video_id):
    http_cfg = cfg["http"]
    headers = {
        "User-Agent": http_cfg["user_agent"],
        "Referer": "https://www.douyin.com/video/{}".format(video_id),
        "Accept": "*/*",
    }
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(
        request, timeout=http_cfg["download_timeout_seconds"]
    ) as response, open(dest, "wb") as handle:
        shutil.copyfileobj(response, handle)
    return os.path.getsize(dest)


def extract_audio(ffmpeg, video_path, wav_path):
    proc = subprocess.run(
        [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            video_path,
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            wav_path,
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    if proc.returncode != 0:
        raise ScriptError(
            "ffmpeg_failed", returncode=proc.returncode, tail=(proc.stderr or "")[-400:]
        )


def run_whisper(whisper, wav_path, workdir, model, cfg):
    transcript_cfg = cfg["transcript"]
    env = os.environ.copy()
    if "/" in model and not os.path.isabs(model) and not os.path.exists(model):
        cache_dir = os.path.expanduser(
            "~/.cache/huggingface/hub/models--" + model.replace("/", "--")
        )
        if os.path.isdir(cache_dir):
            env["HF_HUB_OFFLINE"] = "1"
    output_name = "transcript"
    cmd = [
        whisper,
        wav_path,
        "--model",
        model,
        "--language",
        transcript_cfg["language"],
        "--output-dir",
        workdir,
        "--output-name",
        output_name,
        "--output-format",
        "json",
        "--word-timestamps",
        "True",
        "--initial-prompt",
        transcript_cfg["initial_prompt"],
        "--verbose",
        "False",
    ]
    proc = subprocess.run(
        cmd, capture_output=True, text=True, env=env, timeout=900
    )
    if proc.returncode != 0:
        raise ScriptError(
            "whisper_failed",
            returncode=proc.returncode,
            tail=((proc.stderr or "") + (proc.stdout or ""))[-500:],
        )
    path = os.path.join(workdir, output_name + ".json")
    try:
        with open(path, encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, ValueError) as exc:
        raise ScriptError("transcript_json_missing", message=str(exc))
    return parse_transcript(payload, cfg)


def build_note(generated, transcript, cfg, date_str, model, video_id):
    labels = cfg["labels"]
    detail = generated["detail"]
    page = generated.get("page") or {}
    video = detail.get("video") or {}
    author = detail.get("author") or {}
    stats = detail.get("statistics") or {}
    offset_hours = cfg["transcript"]["timezone_offset_hours"]

    desc = (detail.get("desc") or "").strip()
    title = clean_inline(detail.get("item_title") or "")
    if not title:
        for line in desc.splitlines():
            if line.strip():
                title = clean_inline(line[:50])
                break
    if not title:
        page_title = (page.get("title") or "").strip()
        suffix = cfg["markers"]["title_suffix"]
        if suffix and page_title.endswith(suffix):
            page_title = page_title[: -len(suffix)].strip()
        title = page_title or labels["untitled"]

    publish_time, summary, chapters = parse_page_meta(
        page.get("text") or "", desc, cfg
    )
    if not publish_time:
        publish_time = (
            format_timestamp(detail.get("create_time"), offset_hours)
            or labels["unknown"]
        )

    nickname = author.get("nickname") or labels["unknown"]
    author_line = labels["author_line"].format(
        author=nickname,
        followers=human_count(author.get("follower_count"), labels["wan_suffix"]),
        liked=human_count(author.get("total_favorited"), labels["wan_suffix"]),
    )

    desc_lines = desc.splitlines()
    if desc_lines:
        desc_block = "\n".join(
            "> " + line if line.strip() else ">" for line in desc_lines
        )
    else:
        desc_block = "> " + labels["no_desc"]

    overview = labels["overview_line"].format(summary=summary) if summary else ""
    chapter_rows = "\n".join(
        "| {time} | {title} | {point} |".format(**chapter) for chapter in chapters
    )
    chapters_table = (
        read_template("video-chapters-table.md.tpl")
        .format(rows=chapter_rows)
        .rstrip()
        if chapters
        else ""
    )
    transcript_rows = "\n".join(
        "| {time} | {text} |".format(**sentence) for sentence in transcript
    )
    transcript_table = (
        read_template("video-transcript-table.md.tpl")
        .format(rows=transcript_rows)
        .rstrip()
    )

    content = read_template("video-note.md.tpl").format(
        title=title,
        author_line=author_line,
        publish_time=publish_time,
        duration=format_duration(video.get("duration")),
        id=video_id,
        likes=stats.get("digg_count", 0),
        comments=stats.get("comment_count", 0),
        collects=stats.get("collect_count", 0),
        shares=stats.get("share_count", 0),
        date=date_str,
        desc_block=desc_block,
        overview=overview,
        chapters_table=chapters_table,
        model=model,
        transcript_table=transcript_table,
    )
    if not content.endswith("\n"):
        content += "\n"
    return content, title, len(chapters)


def safe_filename(title, labels):
    replacement = labels["path_safe_replacement"]
    name = re.sub(r'[\\/:*?"<>|]', replacement, title)
    name = re.sub(r"\s+", " ", name).strip(" .")
    if len(name) > 80:
        name = name[:80].strip()
    return name or labels["untitled"]


def main(argv=None):
    parser = argparse.ArgumentParser(description="Create a Markdown note from a Douyin video")
    parser.add_argument("source", help="video URL or numeric video ID")
    parser.add_argument("--out-dir", default="douyin/videos", help="note output directory")
    parser.add_argument("--model", default=None, help="mlx-whisper model repo or path")
    parser.add_argument("--date", default=None, help="date label, YYYY-MM-DD")
    parser.add_argument("--force", action="store_true", help="overwrite existing note")
    parser.add_argument("--keep-workdir", action="store_true", help="keep temporary files")
    parser.add_argument("--work-dir", default=None, help="explicit working directory")
    args = parser.parse_args(argv)

    cfg = load_config()
    labels = cfg["labels"]
    tz = datetime.timezone(
        datetime.timedelta(hours=cfg["transcript"]["timezone_offset_hours"])
    )
    date_str = args.date or datetime.datetime.now(tz).strftime("%Y-%m-%d")
    model = args.model or cfg["transcript"]["model"]

    workdir = None
    created_workdir = False
    try:
        video_id = parse_video_id(args.source)
        for command in ("ego-browser", "ffmpeg", "mlx_whisper"):
            if find_command(command) is None:
                raise ScriptError("missing_command", command=command)

        if args.work_dir:
            workdir = os.path.abspath(args.work_dir)
            os.makedirs(workdir, exist_ok=True)
        else:
            workdir = tempfile.mkdtemp(prefix="douyin-video-")
            created_workdir = True

        captured = capture_with_ego(video_id, workdir, cfg)
        detail = captured["detail"]
        video = detail.get("video") or {}
        urls = (video.get("play_addr") or {}).get("url_list") or []
        if not urls:
            for bit_rate in video.get("bit_rate") or []:
                urls = ((bit_rate.get("play_addr") or {}).get("url_list")) or []
                if urls:
                    break
        if not urls:
            raise ScriptError("media_url_missing")

        video_path = os.path.join(workdir, "video.mp4")
        try:
            size = download_media(urls[0], video_path, cfg, video_id)
        except Exception as exc:
            raise ScriptError("download_failed", message=str(exc))
        if not size or size < 1024:
            raise ScriptError("download_too_small", bytes=size)

        wav_path = os.path.join(workdir, "audio.wav")
        extract_audio(find_command("ffmpeg"), video_path, wav_path)
        transcript = run_whisper(
            find_command("mlx_whisper"), wav_path, workdir, model, cfg
        )

        content, title, chapter_count = build_note(
            captured, transcript, cfg, date_str, model, video_id
        )
        filename = safe_filename(title, labels) + ".md"
        out_dir = os.path.abspath(args.out_dir)
        os.makedirs(out_dir, exist_ok=True)
        out_path = os.path.join(out_dir, filename)
        if os.path.exists(out_path) and not args.force:
            raise ScriptError("file_exists", path=out_path)
        with open(out_path, "w", encoding="utf-8") as handle:
            handle.write(content)

        result = {
            "ok": True,
            "path": out_path,
            "id": video_id,
            "title": title,
            "transcript_sentences": len(transcript),
            "chapters": chapter_count,
            "model": model,
            "workdir": workdir if (args.keep_workdir or args.work_dir) else None,
        }
        return emit(result)
    except ScriptError as exc:
        return fail(exc.code, **exc.details)
    except subprocess.TimeoutExpired as exc:
        return fail("command_timeout", command=str(getattr(exc, "cmd", ""))[:200])
    except Exception as exc:
        return fail("unexpected_error", message=str(exc))
    finally:
        if created_workdir and not args.keep_workdir and workdir:
            shutil.rmtree(workdir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
