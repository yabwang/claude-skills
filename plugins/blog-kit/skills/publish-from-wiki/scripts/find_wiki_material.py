#!/usr/bin/env python3
"""find_wiki_material.py — 从本地 llm-wiki 知识库检索可用于博客发布的素材。

检索范围：<wiki>/wiki/topics/*.md（主）与 <wiki>/wiki/concepts/*.md（辅）。
知识库路径优先级：--wiki 参数 > 环境变量 OBSIDIAN_VAULT（兼容 LLM_WIKI_PATH）>
当前目录向上查找 > Obsidian vault 注册表 > 约定候选路径。

用法：
  python3 find_wiki_material.py 意图识别
  python3 find_wiki_material.py 2026-10-26-DSPy技术介绍
  python3 find_wiki_material.py DSPy --json
  python3 find_wiki_material.py --wiki ~/IdeaProjects/llm-wiki 评测

退出码：0 成功（可能无候选）；2 未找到知识库。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

WIKI_CANDIDATES = [
    Path.home() / "IdeaProjects" / "llm-wiki",
    Path.home() / "Documents" / "Obsidian" / "wiki-kb",
    Path.home() / "Documents" / "Obsidian",
]
OBSIDIAN_REGISTRY = Path.home() / "Library" / "Application Support" / "obsidian" / "obsidian.json"

DATE_PREFIX_RE = re.compile(r"^\d{4}-\d{2}-\d{2}-?")
WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]+)?(?:\|[^\]]+)?\]\]")
DATE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})$")


def is_wiki(path: Path) -> bool:
    return (path / "wiki").is_dir() or (path / "log.md").is_file()


def obsidian_vaults() -> List[Path]:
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


def cwd_vault() -> Optional[Path]:
    current = Path.cwd().resolve()
    for candidate in [current, *current.parents]:
        if (candidate / "wiki").is_dir() and (candidate / ".obsidian").exists():
            return candidate
    return None


def resolve_wiki(arg_value: Optional[str]) -> Optional[Path]:
    if arg_value:
        path = Path(arg_value).expanduser()
        return path if is_wiki(path) else None
    env_value = os.environ.get("OBSIDIAN_VAULT") or os.environ.get("LLM_WIKI_PATH")
    if env_value:
        path = Path(env_value).expanduser()
        return path if is_wiki(path) else None
    found = cwd_vault()
    if found:
        return found
    for path in obsidian_vaults():
        if is_wiki(path):
            return path
    for path in WIKI_CANDIDATES:
        if is_wiki(path):
            return path
    return None


def clean_text(text: str, limit: int = 220) -> str:
    text = WIKILINK_RE.sub(lambda m: m.group(1), text)
    text = text.replace("**", "").replace("`", "")
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return text


def parse_document(text: str) -> Dict[str, str]:
    meta = {"created": "", "updated": "", "title": "", "summary": ""}
    body_start = 0
    lines = text.splitlines()
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                for j in range(1, i):
                    key, sep, value = lines[j].partition(":")
                    if sep and key.strip() in ("created", "updated"):
                        value = value.strip().strip('"').strip("'")
                        if DATE_RE.match(value):
                            meta[key.strip()] = value
                body_start = i + 1
                break
    for line in lines[body_start:]:
        stripped = line.strip()
        if not meta["title"] and stripped.startswith("# "):
            meta["title"] = stripped[2:].strip()
            continue
        if not meta["summary"] and stripped.startswith(">"):
            content = stripped.lstrip(">").strip()
            if content and not content.startswith("[!"):
                meta["summary"] = clean_text(content)
        if meta["title"] and meta["summary"]:
            break
    return meta


def score_item(query: str, stem: str, title: str, summary: str, body: str) -> int:
    if not query:
        return 1
    q = query.lower().strip()
    if not q:
        return 1
    stem_l = stem.lower()
    clean_stem = DATE_PREFIX_RE.sub("", stem_l)
    title_l = title.lower()
    if q in (stem_l, clean_stem) or q == clean_stem + ".md":
        return 100
    if q in clean_stem or q in stem_l:
        return 80
    if q in title_l:
        return 70
    if q in (summary or "").lower():
        return 40
    tokens = [t for t in re.split(r"\s+", q) if t]
    haystack = f"{title_l} {summary.lower()} {body.lower()}"
    if len(tokens) > 1 and all(t in haystack for t in tokens):
        return 30
    if q in body.lower():
        return 20
    return 0


def collect(wiki: Path, sub: str, query: str) -> List[Dict[str, object]]:
    base = wiki / "wiki" / sub
    if not base.is_dir():
        return []
    items: List[Dict[str, object]] = []
    for path in sorted(base.glob("*.md")):
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        meta = parse_document(text)
        title = meta["title"] or path.stem
        score = score_item(query, path.stem, title, meta["summary"], text)
        if score <= 0:
            continue
        items.append(
            {
                "path": path.relative_to(wiki).as_posix(),
                "stem": path.stem,
                "title": title,
                "created": meta["created"],
                "updated": meta["updated"],
                "summary": meta["summary"],
                "score": score,
            }
        )
    # 同分按日期倒序，再按分数倒序（Python 排序稳定，先排次要键）
    items.sort(key=lambda x: str(x["updated"] or x["created"]), reverse=True)
    items.sort(key=lambda x: int(x["score"]), reverse=True)
    return items


def render(wiki: Path, query: str, topics: List[Dict[str, object]], concepts: List[Dict[str, object]]) -> str:
    lines = ["# llm-wiki 素材候选", ""]
    lines.append(f"- 知识库：{wiki}")
    lines.append(f"- 检索词：{query or '（空，列出最近主题）'}")
    lines.append("")
    if not topics and not concepts:
        lines.append("未找到匹配的主题笔记或概念笔记。")
        return "\n".join(lines) + "\n"

    def render_group(title: str, items: List[Dict[str, object]]) -> None:
        lines.append(f"## {title}")
        lines.append("")
        if not items:
            lines.append("（无）")
            lines.append("")
            return
        for idx, item in enumerate(items, 1):
            lines.append(f"### [{idx}] {item['title']}")
            lines.append(f"- 文件：{item['path']}")
            dates = []
            if item["created"]:
                dates.append(f"created {item['created']}")
            if item["updated"]:
                dates.append(f"updated {item['updated']}")
            if dates:
                lines.append(f"- 日期：{' / '.join(dates)}")
            if item["summary"]:
                lines.append(f"- 摘要：{item['summary']}")
            lines.append("")

    render_group("主题笔记（wiki/topics）", topics)
    render_group("相关概念（wiki/concepts）", concepts)
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="从本地 llm-wiki 知识库检索博客素材")
    parser.add_argument("query", nargs="*", help="主题文件名或关键词")
    parser.add_argument("--wiki", help="知识库路径，也可用环境变量 OBSIDIAN_VAULT（兼容 LLM_WIKI_PATH）指定")
    parser.add_argument("--limit", type=int, default=10, help="主题最多返回条数，默认 10")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)

    wiki = resolve_wiki(args.wiki)
    if wiki is None:
        print(
            "未找到知识库：请用 --wiki 指定，或设置环境变量 OBSIDIAN_VAULT（兼容 LLM_WIKI_PATH），"
            "约定路径包括 ~/IdeaProjects/llm-wiki、~/Documents/Obsidian/wiki-kb、~/Documents/Obsidian",
            file=sys.stderr,
        )
        return 2

    query = " ".join(args.query).strip()
    topics = collect(wiki, "topics", query)[: max(args.limit, 0)]
    concepts = collect(wiki, "concepts", query)[:5]

    if args.json:
        payload = {
            "wiki": str(wiki),
            "query": query,
            "topics": topics,
            "concepts": concepts,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(render(wiki, query, topics, concepts))
    return 0


if __name__ == "__main__":
    sys.exit(main())
