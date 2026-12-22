#!/usr/bin/env python3
"""从本地 llm-wiki 知识库提取窗口期内的 AI 动态线索。

只读两个数据源，不联网：
1. <wiki>/log.md 中日期在窗口期内的变更日志条目
2. <wiki>/wiki/topics/*.md 中创建或更新日期在窗口期内的主题笔记

知识库路径查找顺序：--wiki 参数 > 环境变量 OBSIDIAN_VAULT（兼容 LLM_WIKI_PATH）>
当前目录向上查找 > Obsidian vault 注册表 > 约定候选路径。

用法：
  python3 fetch-news.py --days 7
  python3 fetch-news.py --since 2026-12-01 --topic Agent
  python3 fetch-news.py --wiki ~/IdeaProjects/llm-wiki --json

退出码：0 成功（可能为空）；2 未找到知识库或参数错误。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

WIKI_CANDIDATES = [
    Path.home() / "IdeaProjects" / "llm-wiki",
    Path.home() / "Documents" / "Obsidian" / "wiki-kb",
    Path.home() / "Documents" / "Obsidian",
]
OBSIDIAN_REGISTRY = Path.home() / "Library" / "Application Support" / "obsidian" / "obsidian.json"

LOG_HEADING_RE = re.compile(r"^##\s+(\d{4}-\d{2}-\d{2})\s*(.*)$")
SUMMARY_RE = re.compile(r"^\*\*(结论|核心观点|核心发现|摘要|更新说明)\*\*[：:]\s*(.+)$")
WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]+)?(?:\|[^\]]+)?\]\]")
DATE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})$")

SKIP_LOG_KINDS = {"lint", "todo", "cleanup"}
SKIP_TOPIC_STEMS = {
    "AI-Knowledge-Map",
    "Technical-Solutions-Index",
    "Agent-Development-Overview",
}


def _is_wiki(path):
    return (path / "wiki").is_dir() or (path / "log.md").is_file()


def _obsidian_vaults():
    try:
        data = json.loads(OBSIDIAN_REGISTRY.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    vaults = []
    for info in data.get("vaults", {}).values():
        if not isinstance(info, dict) or not info.get("path"):
            continue
        path = Path(info["path"]).expanduser()
        vaults.append((0 if info.get("open") else 1, path))
    vaults.sort(key=lambda item: item[0])
    return [path for _, path in vaults]


def _cwd_vault():
    current = Path.cwd().resolve()
    for candidate in [current, *current.parents]:
        if (candidate / "wiki").is_dir() and (candidate / ".obsidian").exists():
            return candidate
    return None


def resolve_wiki(arg_value):
    if arg_value:
        path = Path(arg_value).expanduser()
        return path if _is_wiki(path) else None
    env_value = os.environ.get("OBSIDIAN_VAULT") or os.environ.get("LLM_WIKI_PATH")
    if env_value:
        path = Path(env_value).expanduser()
        return path if _is_wiki(path) else None
    cwd_vault = _cwd_vault()
    if cwd_vault:
        return cwd_vault
    for path in _obsidian_vaults():
        if _is_wiki(path):
            return path
    for path in WIKI_CANDIDATES:
        if _is_wiki(path):
            return path
    return None


def clean_text(text, limit=220):
    text = WIKILINK_RE.sub(lambda m: m.group(1), text)
    text = text.replace("**", "").replace("`", "")
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return text


def extract_log_entries(log_text, since):
    entries = []
    current = None
    for raw_line in log_text.splitlines():
        line = raw_line.rstrip()
        heading = LOG_HEADING_RE.match(line)
        if heading:
            if current:
                entries.append(current)
            day_str, rest = heading.group(1), heading.group(2).strip()
            kind, title = "", rest
            if "|" in rest:
                left, right = rest.split("|", 1)
                kind, title = left.strip(), right.strip()
            elif rest:
                title = rest
            current = {
                "date": day_str,
                "kind": kind,
                "title": title,
                "lines": [],
            }
            continue
        if line.startswith("## "):
            if current:
                entries.append(current)
                current = None
            continue
        if current is not None:
            current["lines"].append(line)
    if current:
        entries.append(current)

    results = []
    for entry in entries:
        try:
            entry_date = datetime.strptime(entry["date"], "%Y-%m-%d").date()
        except ValueError:
            continue
        if entry_date < since:
            continue
        if entry["kind"].lower() in SKIP_LOG_KINDS:
            continue
        summary = ""
        for line in entry["lines"]:
            m = SUMMARY_RE.match(line.strip())
            if m and m.group(2).strip():
                summary = clean_text(m.group(2))
                break
        if not summary:
            for line in entry["lines"]:
                stripped = line.strip()
                if (
                    not stripped
                    or stripped == "---"
                    or stripped.startswith("**创建笔记**")
                    or stripped.startswith("**连接到**")
                    or stripped.startswith("**更新笔记**")
                ):
                    continue
                summary = clean_text(stripped.lstrip("- ").strip())
                break
        body = "\n".join(entry["lines"])
        notes = []
        for target in WIKILINK_RE.findall(body):
            target = target.strip()
            if target and target not in notes:
                notes.append(target)
        if not entry["title"]:
            continue
        results.append(
            {
                "source": "log",
                "date": entry["date"],
                "kind": entry["kind"] or "log",
                "title": entry["title"],
                "summary": summary,
                "notes": notes[:8],
            }
        )
    return results


def parse_frontmatter(text):
    if not text.startswith("---"):
        return {}
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}
    fm = {}
    for line in parts[1].splitlines():
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key in ("created", "updated"):
            fm[key] = value
    fm["_body"] = parts[2]
    return fm


def extract_topic(path, since):
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    fm = parse_frontmatter(text)
    dates = []
    for key in ("created", "updated"):
        value = fm.get(key, "")
        if DATE_RE.match(value):
            try:
                dates.append(datetime.strptime(value, "%Y-%m-%d").date())
            except ValueError:
                pass
    if not dates:
        return None
    entry_date = max(dates)
    if entry_date < since:
        return None
    body = fm.get("_body", "")
    title = ""
    summary = ""
    for line in body.splitlines():
        stripped = line.strip()
        if not title and stripped.startswith("# "):
            title = stripped[2:].strip()
            continue
        if not summary and stripped.startswith(">"):
            content = stripped.lstrip(">").strip()
            if not content or content.startswith("[!"):
                continue
            summary = clean_text(content)
    if not title:
        title = path.stem
    return {
        "source": "topic",
        "date": entry_date.strftime("%Y-%m-%d"),
        "kind": "topic",
        "title": title,
        "summary": summary,
        "notes": [path.name],
    }


def filter_topic(items, keywords):
    if not keywords:
        return items
    lowered = [k.lower() for k in keywords]
    matched = []
    for item in items:
        haystack = " ".join(
            [item["title"], item["summary"], " ".join(item["notes"])]
        ).lower()
        if any(k in haystack for k in lowered):
            matched.append(item)
    return matched


def render_markdown(wiki, since, until, keywords, log_entries, topics):
    lines = []
    lines.append("# llm-wiki 动态线索")
    lines.append("")
    lines.append(f"- 知识库：{wiki}")
    lines.append(f"- 时间窗口：{since.isoformat()} 至 {until.isoformat()}")
    if keywords:
        lines.append(f"- 主题筛选：{', '.join(keywords)}")
    lines.append(f"- 日志条目：{len(log_entries)} 条；主题笔记：{len(topics)} 篇")
    lines.append("")
    lines.append(
        "注意：写入博客前必须按仓库规则筛选并脱敏，内部组织/项目/系统名称、内网 URL、内部路径与非公开业务数据不得写入。"
    )
    lines.append("")
    if not log_entries and not topics:
        lines.append("窗口期内没有可用的知识库条目。")
        return "\n".join(lines) + "\n"
    lines.append("## 一、日志条目")
    lines.append("")
    if not log_entries:
        lines.append("（无）")
        lines.append("")
    for item in log_entries:
        lines.append(f"### {item['date']} | {item['kind']} | {item['title']}")
        if item["summary"]:
            lines.append(f"- 摘要：{item['summary']}")
        if item["notes"]:
            lines.append(f"- 关联笔记：{'、'.join(item['notes'])}")
        lines.append("")
    lines.append("## 二、主题笔记")
    lines.append("")
    if not topics:
        lines.append("（无）")
        lines.append("")
    for item in topics:
        lines.append(f"### {item['date']} | {item['title']}")
        if item["summary"]:
            lines.append(f"- 摘要：{item['summary']}")
        lines.append(f"- 文件：{item['notes'][0] if item['notes'] else ''}")
        lines.append("")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="从本地 llm-wiki 知识库提取窗口期内的 AI 动态线索（不联网）"
    )
    parser.add_argument("--wiki", help="知识库路径，也可用环境变量 OBSIDIAN_VAULT（兼容 LLM_WIKI_PATH）指定")
    parser.add_argument("--days", type=int, default=7, help="时间窗口天数，默认 7")
    parser.add_argument("--since", help="起始日期 YYYY-MM-DD，优先级高于 --days")
    parser.add_argument("--topic", help="主题关键词，多个用逗号分隔")
    parser.add_argument("--limit", type=int, default=40, help="每类最多输出条数，默认 40")
    parser.add_argument("--json", action="store_true", help="输出 JSON 格式")
    args = parser.parse_args(argv)

    today = date.today()
    if args.since:
        try:
            since = datetime.strptime(args.since, "%Y-%m-%d").date()
        except ValueError:
            print("参数错误：--since 必须是 YYYY-MM-DD 格式", file=sys.stderr)
            return 2
    else:
        since = today - timedelta(days=max(args.days, 0))
    until = today

    wiki = resolve_wiki(args.wiki)
    if wiki is None:
        print(
            "未找到知识库：请用 --wiki 指定，或设置环境变量 OBSIDIAN_VAULT（兼容 LLM_WIKI_PATH），"
            "约定路径包括 ~/IdeaProjects/llm-wiki、~/Documents/Obsidian/wiki-kb、~/Documents/Obsidian",
            file=sys.stderr,
        )
        return 2

    keywords = []
    if args.topic:
        keywords = [k.strip() for k in args.topic.split(",") if k.strip()]

    log_entries = []
    log_path = wiki / "log.md"
    if log_path.is_file():
        log_entries = extract_log_entries(
            log_path.read_text(encoding="utf-8", errors="ignore"), since
        )

    topics = []
    topics_dir = wiki / "wiki" / "topics"
    if topics_dir.is_dir():
        for path in sorted(topics_dir.glob("*.md")):
            if path.stem in SKIP_TOPIC_STEMS:
                continue
            item = extract_topic(path, since)
            if item:
                topics.append(item)

    if keywords:
        log_entries = filter_topic(log_entries, keywords)
        topics = filter_topic(topics, keywords)

    log_entries.sort(key=lambda x: x["date"], reverse=True)
    topics.sort(key=lambda x: x["date"], reverse=True)
    log_entries = log_entries[: max(args.limit, 0)]
    topics = topics[: max(args.limit, 0)]

    if args.json:
        payload = {
            "wiki": str(wiki),
            "since": since.isoformat(),
            "until": until.isoformat(),
            "keywords": keywords,
            "log_entries": log_entries,
            "topics": topics,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(render_markdown(wiki, since, until, keywords, log_entries, topics))
    return 0


if __name__ == "__main__":
    sys.exit(main())
