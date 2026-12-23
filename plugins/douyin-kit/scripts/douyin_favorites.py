#!/usr/bin/env python3
"""拉取抖音收藏夹并生成 Markdown 清单（可选 AI 关键词筛选）。

用法：
  python3 douyin_favorites.py [--ai-only] [--out-dir douyin] [--date YYYY-MM-DD] [--filename NAME]

输出成功时向 stdout 打印 JSON：{"ok": true, "path": ..., "total": ..., ...}
错误时打印 {"ok": false, "error": "..."} 并返回非零退出码。
"""

import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import time

from douyin_common import emit, fail, load_config, read_template

CLI = "douyin-open-cli"
PAGE_SIZE = 30
MAX_PAGES = 100
PAGE_DELAY_SECONDS = 0.4


class CliError(Exception):
    def __init__(self, code, **details):
        super().__init__(code)
        self.code = code
        self.details = details


def parse_json(text):
    text = (text or "").strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except ValueError:
        return None


def check_cli():
    if shutil.which(CLI) is None:
        raise CliError("missing_command", command=CLI)


def cli_version(cfg):
    proc = subprocess.run(
        [CLI, "--version"], capture_output=True, text=True, timeout=30
    )
    raw = ((proc.stdout or "") + (proc.stderr or "")).strip()
    prefix = cfg["labels"]["cli_version_prefix"]
    if raw.startswith(prefix):
        raw = raw[len(prefix) :].strip()
    if not raw:
        return "unknown"
    return raw.splitlines()[0].strip()


def check_auth():
    proc = subprocess.run(
        [CLI, "auth", "status"], capture_output=True, text=True, timeout=60
    )
    payload = parse_json(proc.stdout)
    if proc.returncode != 0 or not payload or not payload.get("ok"):
        raise CliError("auth_status_failed", stderr=(proc.stderr or "")[-400:])
    status = payload.get("data") or {}
    if not status.get("logged_in"):
        raise CliError("not_logged_in", credential_status=status.get("credential_status"))


def fetch_page(count, max_time):
    proc = subprocess.run(
        [
            CLI,
            "user",
            "favorites",
            "--count",
            str(count),
            "--min-time",
            "0",
            "--max-time",
            str(max_time),
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    payload = parse_json(proc.stdout)
    if payload is None:
        raise CliError(
            "invalid_cli_output",
            returncode=proc.returncode,
            stderr=(proc.stderr or "")[-400:],
        )
    if not payload.get("ok"):
        error = payload.get("error") or {}
        raise CliError(
            str(error.get("code") or "api_error"),
            message=error.get("message"),
            log_id=error.get("log_id"),
        )
    inner = (payload.get("data") or {}).get("data")
    if not isinstance(inner, dict):
        raise CliError("unexpected_response")
    return inner


def fetch_all_pages():
    now_us = int(time.time() * 1_000_000)
    max_time = now_us
    order = []
    seen = set()
    details = {}
    filtered_total = 0
    pages = 0

    for _ in range(MAX_PAGES):
        inner = fetch_page(PAGE_SIZE, max_time)
        pages += 1
        for item_id in inner.get("ItemIds") or []:
            item_id = str(item_id)
            if item_id not in seen:
                seen.add(item_id)
                order.append(item_id)
        for item in inner.get("Items") or []:
            base = (item.get("ItemInfo") or {}).get("BaseInfo") or {}
            item_id = str(base.get("Id") or "")
            if item_id:
                details.setdefault(item_id, item)
        filtered_total += len(inner.get("FilterReason") or {})
        cursor = inner.get("Cursor")
        has_more = inner.get("HasMore")
        if not has_more or not cursor or str(cursor) == str(max_time):
            break
        max_time = cursor
        time.sleep(PAGE_DELAY_SECONDS)

    return order, details, filtered_total, pages


def clean_inline(text):
    return " ".join((text or "").split())


def author_of(item):
    related = item.get("RelatedUserInfo") or {}
    for info in related.values():
        base = (info or {}).get("BaseInfo") or {}
        nickname = clean_inline(base.get("Nickname") or "")
        if nickname:
            return nickname
    return None


def build_ai_matcher(cfg):
    pattern = re.compile("|".join(cfg["ai_keywords"]), re.IGNORECASE)
    include_ids = set(cfg.get("manual_include_ids") or [])
    exclude_ids = set(cfg.get("manual_exclude_ids") or [])

    def is_ai(video_id, item, labels):
        if video_id in include_ids:
            return True
        if video_id in exclude_ids:
            return False
        base = item["ItemInfo"]["BaseInfo"]
        author = author_of(item) or labels["unknown"]
        text = " ".join(
            [
                base.get("ItemTitle") or "",
                base.get("Desc") or "",
                base.get("Caption") or "",
                author,
            ]
        )
        return bool(pattern.search(text))

    return is_ai


def title_of(base, labels):
    title = clean_inline(base.get("ItemTitle") or "")
    if title:
        return title
    desc = (base.get("Desc") or base.get("Caption") or "").strip()
    for line in desc.splitlines():
        if line.strip():
            title = clean_inline(line)
            break
    if not title:
        return labels["untitled"]
    if len(title) > 50:
        title = title[:50] + "…"
    return title


def format_time(timestamp, offset_hours):
    if not timestamp:
        return None
    tz = datetime.timezone(datetime.timedelta(hours=offset_hours))
    return datetime.datetime.fromtimestamp(int(timestamp), tz).strftime("%Y-%m-%d")


def desc_block(text, labels):
    lines = (text or "").strip().splitlines()
    if not lines:
        return "> " + labels["no_desc"]
    return "\n".join("> " + line if line.strip() else ">" for line in lines)


def scan_note_stems(out_dir):
    """扫描 <out_dir>/videos 下的笔记，按视频链接建立 id -> 笔记文件名（不含扩展名）映射。"""
    stems = {}
    videos_dir = os.path.join(out_dir, "videos")
    if not os.path.isdir(videos_dir):
        return stems
    link_re = re.compile(r"https://www\.douyin\.com/video/(\d+)")
    for name in os.listdir(videos_dir):
        if not name.endswith(".md") or name.startswith("."):
            continue
        path = os.path.join(videos_dir, name)
        try:
            with open(path, encoding="utf-8") as handle:
                text = handle.read()
        except OSError:
            continue
        stem = os.path.splitext(name)[0]
        for video_id in link_re.findall(text):
            stems.setdefault(video_id, stem)
    return stems


def render_item(index, video_id, item, cfg, note_stems, item_tpl):
    labels = cfg["labels"]
    info = item["ItemInfo"]
    base = info["BaseInfo"]
    stats = info.get("StatisticsInfo") or {}
    desc = (base.get("Desc") or base.get("Caption") or "").strip()
    kind = labels["kind_image"] if info.get("Images") else labels["kind_video"]
    extra = ""
    if video_id in note_stems:
        extra = labels["detail_note_link"].format(stem=note_stems[video_id]) + "\n"
    return item_tpl.format(
        index=index,
        title=title_of(base, labels),
        author=author_of(item) or labels["unknown"],
        kind=kind,
        publish_time=format_time(
            base.get("CreateTime"), cfg["transcript"]["timezone_offset_hours"]
        )
        or labels["unknown"],
        id=video_id,
        extra=extra,
        likes=stats.get("DiggCountI64", 0),
        comments=stats.get("CommentCountI64", 0),
        collects=stats.get("CollectCount", 0),
        shares=stats.get("ShareCountI64", 0),
        desc_block=desc_block(desc, labels),
    )


def build_document(
    order, details, filtered_total, ai_only, cfg, cli_version_text, date_str, note_stems
):
    labels = cfg["labels"]
    detail_ids = [vid for vid in order if vid in details]
    only_ids = [vid for vid in order if vid not in details]
    item_tpl = read_template("favorites-item.md.tpl")

    if ai_only:
        is_ai = build_ai_matcher(cfg)
        selected = [vid for vid in detail_ids if is_ai(vid, details[vid], labels)]
        header = read_template("favorites-ai.md.tpl").format(
            date=date_str,
            cli_version=cli_version_text,
            kept=len(selected),
            total=len(order),
            detail=len(detail_ids),
            only_ids=len(only_ids),
            filtered=filtered_total,
        )
        items = [
            render_item(idx, vid, details[vid], cfg, note_stems, item_tpl)
            for idx, vid in enumerate(selected, 1)
        ]
        document = header + "\n" + "\n".join(items)
        stats = {"kept": len(selected)}
    else:
        header = read_template("favorites-all.md.tpl").format(
            date=date_str,
            cli_version=cli_version_text,
            total=len(order),
            detail=len(detail_ids),
            only_ids=len(only_ids),
            filtered=filtered_total,
        )
        items = [
            render_item(idx, vid, details[vid], cfg, note_stems, item_tpl)
            for idx, vid in enumerate(detail_ids, 1)
        ]
        rows = "\n".join(
            "| {i} | {vid} | https://www.douyin.com/video/{vid} |".format(i=i, vid=vid)
            for i, vid in enumerate(only_ids, 1)
        )
        only_section = read_template("favorites-only-ids.md.tpl").format(rows=rows)
        document = header + "\n" + "\n".join(items) + "\n" + only_section
        stats = {"kept": len(detail_ids)}

    if not document.endswith("\n"):
        document += "\n"
    return document, len(detail_ids), len(only_ids), stats["kept"]


def main(argv=None):
    parser = argparse.ArgumentParser(description="Export Douyin favorites to Markdown")
    parser.add_argument(
        "--ai-only",
        action="store_true",
        help="keep only AI-related entries from items with details",
    )
    parser.add_argument("--out-dir", default="douyin", help="output directory")
    parser.add_argument("--date", default=None, help="date label, YYYY-MM-DD")
    parser.add_argument("--filename", default=None, help="override output filename")
    args = parser.parse_args(argv)

    cfg = load_config()
    labels = cfg["labels"]
    try:
        check_cli()
        check_auth()
        version_text = cli_version(cfg)
        order, details, filtered_total, pages = fetch_all_pages()
        tz = datetime.timezone(
            datetime.timedelta(hours=cfg["transcript"]["timezone_offset_hours"])
        )
        date_str = args.date or datetime.datetime.now(tz).strftime("%Y-%m-%d")
        note_stems = scan_note_stems(args.out_dir)
        document, detail_count, only_count, kept = build_document(
            order,
            details,
            filtered_total,
            args.ai_only,
            cfg,
            version_text,
            date_str,
            note_stems,
        )
        os.makedirs(args.out_dir, exist_ok=True)
        filename = args.filename or cfg["favorites_filename_pattern"].format(
            date=date_str
        )
        out_path = os.path.join(args.out_dir, filename)
        with open(out_path, "w", encoding="utf-8") as handle:
            handle.write(document)
    except CliError as exc:
        return fail(exc.code, **exc.details)
    except subprocess.TimeoutExpired:
        return fail("cli_timeout")
    except OSError as exc:
        return fail("io_error", message=str(exc))

    return emit(
        {
            "ok": True,
            "path": os.path.abspath(out_path),
            "ai_only": bool(args.ai_only),
            "total": len(order),
            "detail": detail_count,
            "only_ids": only_count,
            "kept": kept,
            "filtered": filtered_total,
            "pages": pages,
            "cli_version": version_text,
        }
    )


if __name__ == "__main__":
    sys.exit(main())
