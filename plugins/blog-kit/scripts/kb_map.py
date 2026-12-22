#!/usr/bin/env python3
"""kb_map.py — 生成博客（wang-blogs）与知识库（llm-wiki）的映射报告。

扫描两侧内容：
- 博客：docs/ai/**/*.md（不含 index.md），提取标题、slug、description、最后修改日期
- 知识库：wiki/topics、wiki/concepts、wiki/entities、wiki/sources

映射关系以 JSON 文件为源（默认 <wiki>/projects/Blog/kb-blog-map.json）：
  {
    "updated": "YYYY-MM-DD",
    "mappings": [
      {"blog": "docs/ai/mcp.md", "wiki": ["MCP-Model-Context-Protocol", "MCP-Apps"]}
    ]
  }

报告包含：映射总览、知识库更新晚于博客的待刷新项、未映射博客与候选笔记、
知识库 topics 中尚未发布为博客的条目、映射文件告警。

用法：
  python3 kb_map.py                        # 输出 Markdown 报告
  python3 kb_map.py --json                 # 输出 JSON
  python3 kb_map.py --write                # 写入 <wiki>/projects/Blog/博客知识库映射.md
  python3 kb_map.py --wiki PATH --blog PATH --top 20

退出码：0 成功；2 未找到博客或知识库。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

WIKI_CANDIDATES = [
    Path.home() / "IdeaProjects" / "llm-wiki",
    Path.home() / "Documents" / "Obsidian" / "wiki-kb",
    Path.home() / "Documents" / "Obsidian",
]
OBSIDIAN_REGISTRY = Path.home() / "Library" / "Application Support" / "obsidian" / "obsidian.json"
NOTE_DIRS = ("topics", "concepts", "entities", "sources")
NAV_TOPICS = {"AI-Knowledge-Map", "Technical-Solutions-Index", "Agent-Development-Overview"}

WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]+)?(?:\|[^\]]+)?\]\]")
DATE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})$")
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")

STOP_EN = {
    "a", "ai", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in", "is",
    "it", "llm", "llms", "of", "on", "or", "system", "systems", "that", "the", "to",
    "with", "vs", "how", "what", "guide", "intro", "introduction", "complete", "full",
    "practical", "basic", "basics", "note", "notes", "tutorial", "part", "theory",
    "learning", "knowledge", "development", "article",
}
STOP_ZH_BIGRAMS = {
    "入门", "原理", "实践", "专题", "体系", "完整", "指南", "教程", "详解", "解析",
    "深度", "学习", "介绍", "机制", "方法", "分析", "设计", "实现", "使用", "基于",
    "什么", "如何", "怎么", "为什么", "一个", "以及", "通过", "中的", "下的",
    "系统", "理论", "开发", "知识", "文章",
}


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


def resolve_blog(arg_value: Optional[str]) -> Optional[Path]:
    if arg_value:
        path = Path(arg_value).expanduser().resolve()
        return path if (path / "docs" / "ai").is_dir() else None
    proc = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True
    )
    if proc.returncode != 0:
        return None
    path = Path(proc.stdout.strip())
    return path if (path / "docs" / "ai").is_dir() else None


def clean_text(text: str, limit: int = 160) -> str:
    text = WIKILINK_RE.sub(lambda m: m.group(1), text)
    text = text.replace("**", "").replace("`", "")
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return text


def en_tokens(text: str) -> Set[str]:
    result = set()
    for token in re.findall(r"[A-Za-z][A-Za-z0-9+#.]*", text):
        token = token.lower().strip(".")
        if len(token) >= 2 and token not in STOP_EN:
            result.add(token)
    return result


def zh_bigrams(text: str) -> Set[str]:
    result = set()
    for run in re.findall(r"[\u4e00-\u9fff]+", text):
        if len(run) < 2:
            continue
        for i in range(len(run) - 1):
            bg = run[i : i + 2]
            if bg not in STOP_ZH_BIGRAMS:
                result.add(bg)
    return result


def parse_markdown_meta(text: str) -> Dict[str, str]:
    meta = {"created": "", "updated": "", "title": "", "summary": "", "description": ""}
    lines = text.splitlines()
    body_start = 0
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                for j in range(1, i):
                    key, sep, value = lines[j].partition(":")
                    if not sep:
                        continue
                    key = key.strip()
                    value = value.strip().strip('"').strip("'")
                    if key in ("created", "updated") and DATE_RE.match(value):
                        meta[key] = value
                    elif key == "description":
                        meta["description"] = value
                body_start = i + 1
                break
    in_fence = False
    for line in lines[body_start:]:
        stripped = line.strip()
        if FENCE_RE.match(stripped):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if not meta["title"] and stripped.startswith("# "):
            meta["title"] = stripped[2:].strip()
        elif not meta["summary"] and stripped.startswith(">"):
            content = stripped.lstrip(">").strip()
            if content and not content.startswith("[!"):
                meta["summary"] = clean_text(content)
        if meta["title"] and meta["summary"]:
            break
    return meta


def load_wiki_notes(wiki: Path) -> Tuple[List[Dict[str, object]], Dict[str, List[Dict[str, object]]]]:
    notes: List[Dict[str, object]] = []
    by_stem: Dict[str, List[Dict[str, object]]] = {}
    for dirname in NOTE_DIRS:
        base = wiki / "wiki" / dirname
        if not base.is_dir():
            continue
        for path in sorted(base.glob("*.md")):
            if dirname == "topics" and path.stem in NAV_TOPICS:
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            meta = parse_markdown_meta(text)
            title = meta["title"] or path.stem
            note = {
                "dir": dirname,
                "stem": path.stem,
                "path": path.relative_to(wiki).as_posix(),
                "title": title,
                "created": meta["created"],
                "updated": meta["updated"],
                "latest": meta["updated"] or meta["created"],
                "summary": meta["summary"],
                "tokens_en": en_tokens(path.stem.replace("-", " ").replace("_", " ") + " " + title),
                "tokens_zh": zh_bigrams(title),
            }
            notes.append(note)
            by_stem.setdefault(path.stem, []).append(note)
    return notes, by_stem


def load_blogs(blog: Path) -> List[Dict[str, object]]:
    base = blog / "docs" / "ai"
    articles: List[Dict[str, object]] = []

    def last_modified(rel: str, file_path: Path) -> str:
        git_date = ""
        proc = subprocess.run(
            ["git", "-C", str(blog), "log", "-1", "--format=%cs", "--", rel],
            capture_output=True,
            text=True,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            git_date = proc.stdout.strip()
        mtime_date = ""
        try:
            mtime_date = datetime.fromtimestamp(file_path.stat().st_mtime).strftime("%Y-%m-%d")
        except OSError:
            pass
        return max(git_date, mtime_date)

    for path in sorted(base.rglob("*.md")):
        if path.name == "index.md":
            continue
        rel = path.relative_to(blog).as_posix()
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        meta = parse_markdown_meta(text)
        title = meta["title"] or path.stem
        slug = "/" + path.relative_to(blog / "docs").with_suffix("").as_posix()
        if slug.endswith("/index"):
            slug = slug[: -len("/index")]
        stem = path.stem
        articles.append(
            {
                "path": rel,
                "slug": slug,
                "stem": stem,
                "title": title,
                "description": meta["description"],
                "modified": last_modified(rel, path),
                "tokens_en": en_tokens(stem.replace("-", " ") + " " + title + " " + meta["description"]),
                "tokens_zh": zh_bigrams(title + " " + meta["description"]),
            }
        )
    return articles


def candidate_score(blog_item: Dict[str, object], note: Dict[str, object]) -> float:
    b_en = blog_item["tokens_en"]
    w_en = note["tokens_en"]
    overlap_en = b_en & w_en
    score = 3.0 * len(overlap_en)
    slug_tokens = en_tokens(str(blog_item["stem"]).replace("-", " "))
    stem_l = str(note["stem"]).lower()
    stem_parts = set(re.split(r"[-_]", stem_l))
    for token in slug_tokens:
        if token in stem_parts:
            score += 4.0
        elif token in stem_l:
            score += 2.0
    overlap_zh = blog_item["tokens_zh"] & note["tokens_zh"]
    score += min(len(overlap_zh), 4) * 1.0
    return score


def suggest_candidates(
    blog_item: Dict[str, object], notes: List[Dict[str, object]], limit: int = 5
) -> List[Dict[str, object]]:
    scored = []
    for note in notes:
        if note["dir"] == "sources":
            continue
        score = candidate_score(blog_item, note)
        if score >= 5.0:
            scored.append((score, note))
    scored.sort(key=lambda x: (-x[0], str(x[1]["stem"])))
    out = []
    for score, note in scored[:limit]:
        out.append({"stem": note["stem"], "dir": note["dir"], "title": note["title"], "score": score})
    return out


def load_map(map_path: Path) -> Tuple[List[Dict[str, object]], List[str]]:
    warnings: List[str] = []
    if not map_path.is_file():
        warnings.append(f"映射文件尚未创建：{map_path.name}")
        return [], warnings
    try:
        data = json.loads(map_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        warnings.append(f"映射文件解析失败：{map_path}（{exc}）")
        return [], warnings
    mappings = data.get("mappings", [])
    if not isinstance(mappings, list):
        warnings.append("映射文件格式错误：mappings 应为数组")
        return [], warnings
    cleaned: List[Dict[str, object]] = []
    for idx, entry in enumerate(mappings, 1):
        if not isinstance(entry, dict) or not entry.get("blog") or not isinstance(entry.get("wiki"), list):
            warnings.append(f"第 {idx} 条映射格式错误，已跳过")
            continue
        blog_rel = str(entry["blog"]).strip()
        wiki_list = []
        for stem in entry["wiki"]:
            stem = str(stem).strip()
            if stem.endswith(".md"):
                stem = stem[:-3]
            if stem and stem not in wiki_list:
                wiki_list.append(stem)
        cleaned.append({"blog": blog_rel, "wiki": wiki_list})
    return cleaned, warnings


def date_gt(a: str, b: str) -> bool:
    return bool(a and b and a > b)


def build_report(
    blog_root: Path,
    wiki_root: Path,
    map_path: Path,
    blogs: List[Dict[str, object]],
    notes: List[Dict[str, object]],
    by_stem: Dict[str, List[Dict[str, object]]],
    mappings: List[Dict[str, object]],
    map_warnings: List[str],
    top: int,
) -> Dict[str, object]:
    warnings = list(map_warnings)
    blog_by_path = {b["path"]: b for b in blogs}

    mapped_blog_paths: Set[str] = set()
    mapped_stems: Set[str] = set()
    overview: List[Dict[str, object]] = []
    stale: List[Dict[str, object]] = []

    for entry in mappings:
        blog_rel = str(entry["blog"])
        blog_item = blog_by_path.get(blog_rel)
        if blog_item is None:
            warnings.append(f"映射中的博客文章不存在：{blog_rel}")
        else:
            mapped_blog_paths.add(blog_rel)
        wiki_notes = []
        wiki_latest = ""
        for stem in entry["wiki"]:
            found = by_stem.get(stem)
            if not found:
                warnings.append(f"{blog_rel} 映射的知识库笔记不存在：{stem}")
                continue
            mapped_stems.add(stem)
            note = found[0]
            wiki_notes.append({"stem": stem, "dir": note["dir"], "title": note["title"], "latest": note["latest"]})
            if note["latest"] > wiki_latest:
                wiki_latest = note["latest"]
        blog_date = blog_item["modified"] if blog_item else ""
        is_stale = date_gt(wiki_latest, str(blog_date))
        row = {
            "blog": blog_rel,
            "blog_title": blog_item["title"] if blog_item else "",
            "slug": blog_item["slug"] if blog_item else "",
            "blog_modified": blog_date,
            "wiki": wiki_notes,
            "wiki_latest": wiki_latest,
            "stale": is_stale,
        }
        overview.append(row)
        if is_stale:
            stale.append(row)

    unmapped_blogs = []
    for item in blogs:
        if item["path"] in mapped_blog_paths:
            continue
        unmapped_blogs.append(
            {
                "path": item["path"],
                "slug": item["slug"],
                "title": item["title"],
                "modified": item["modified"],
                "candidates": suggest_candidates(item, notes),
            }
        )

    unmapped_topics = []
    for note in notes:
        if note["dir"] != "topics":
            continue
        if note["stem"] in mapped_stems:
            continue
        unmapped_topics.append(
            {
                "stem": note["stem"],
                "title": note["title"],
                "latest": note["latest"],
                "summary": note["summary"],
            }
        )
    unmapped_topics.sort(key=lambda x: str(x["latest"]), reverse=True)
    total_unmapped_topics = len(unmapped_topics)
    unmapped_topics = unmapped_topics[: max(top, 0)]

    counts = {
        "blogs": len(blogs),
        "mapped_blogs": len(mapped_blog_paths),
        "unmapped_blogs": len(unmapped_blogs),
        "wiki_notes": len(notes),
        "wiki_topics": sum(1 for n in notes if n["dir"] == "topics"),
        "mapped_stems": len(mapped_stems),
        "unmapped_topics_total": total_unmapped_topics,
        "stale": len(stale),
        "warnings": len(warnings),
    }
    return {
        "blog_root": str(blog_root),
        "wiki_root": str(wiki_root),
        "map_file": str(map_path),
        "counts": counts,
        "overview": overview,
        "stale": stale,
        "unmapped_blogs": unmapped_blogs,
        "unmapped_topics": unmapped_topics,
        "warnings": warnings,
    }


def render_markdown(report: Dict[str, object]) -> str:
    c = report["counts"]
    lines: List[str] = []
    lines.append("# 博客与知识库映射报告")
    lines.append("")
    lines.append("> 由 blog-kit 的 `kb_map.py` 生成。映射关系以同目录 `kb-blog-map.json` 为准，请编辑该文件后重新生成。")
    lines.append("")
    lines.append(f"- 生成日期：{datetime.now().strftime('%Y-%m-%d')}")
    lines.append(
        f"- 覆盖：博客 {c['mapped_blogs']}/{c['blogs']} 篇已映射；知识库 {c['wiki_notes']} 篇笔记中 {c['mapped_stems']} 篇被博客引用；"
        f"待刷新 {c['stale']} 篇；告警 {c['warnings']} 条"
    )
    lines.append("")

    lines.append("## 一、映射总览")
    lines.append("")
    if not report["overview"]:
        lines.append("（尚无映射条目）")
        lines.append("")
    else:
        lines.append("| 博客文章 | 知识库笔记 | 博客修改 | 知识库最新 | 备注 |")
        lines.append("|---|---|---|---|---|")
        for row in report["overview"]:
            blog_label = f"`{row['blog']}`"
            if row["slug"]:
                blog_label += f"（{row['slug']}）"
            wiki_label = "、".join(f"[[{w['stem']}]]" for w in row["wiki"]) or "—"
            remark = "待刷新（知识库较新）" if row["stale"] else "—"
            lines.append(
                f"| {blog_label} | {wiki_label} | {row['blog_modified'] or '—'} | {row['wiki_latest'] or '—'} | {remark} |"
            )
        lines.append("")

    lines.append("## 二、待刷新（知识库更新晚于博客）")
    lines.append("")
    if not report["stale"]:
        lines.append("（无）")
        lines.append("")
    else:
        lines.append("| 博客文章 | 知识库笔记 | 博客修改 | 知识库最新 |")
        lines.append("|---|---|---|---|")
        for row in report["stale"]:
            wiki_label = "、".join(f"[[{w['stem']}]]" for w in row["wiki"])
            lines.append(f"| `{row['blog']}` | {wiki_label} | {row['blog_modified']} | {row['wiki_latest']} |")
        lines.append("")

    lines.append("## 三、博客文章未映射到知识库")
    lines.append("")
    if not report["unmapped_blogs"]:
        lines.append("（无）")
        lines.append("")
    else:
        lines.append("| 博客文章 | 标题 | 候选知识库笔记（自动匹配，供确认） |")
        lines.append("|---|---|---|")
        for item in report["unmapped_blogs"]:
            cands = "、".join(f"[[{c['stem']}]]" for c in item["candidates"]) or "—"
            title = str(item["title"]).replace("|", "\\|")
            lines.append(f"| `{item['path']}` | {title} | {cands} |")
        lines.append("")

    lines.append("## 四、知识库主题未发布为博客")
    lines.append("")
    lines.append(
        f"共 {c['unmapped_topics_total']} 篇未映射的 `wiki/topics`，按最近日期倒序显示前 {min(len(report['unmapped_topics']), 999)} 条。"
    )
    lines.append("")
    if not report["unmapped_topics"]:
        lines.append("（无）")
        lines.append("")
    else:
        lines.append("| 主题笔记 | 日期 | 摘要 |")
        lines.append("|---|---|---|")
        for item in report["unmapped_topics"]:
            summary = str(item["summary"]).replace("|", "\\|")
            lines.append(f"| [[{item['stem']}]] | {item['latest'] or '—'} | {summary} |")
        lines.append("")

    lines.append("## 五、映射数据告警")
    lines.append("")
    if not report["warnings"]:
        lines.append("（无）")
        lines.append("")
    else:
        for item in report["warnings"]:
            lines.append(f"- {item}")
        lines.append("")
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="生成博客与知识库映射报告")
    parser.add_argument("--wiki", help="llm-wiki 知识库路径，也可用环境变量 OBSIDIAN_VAULT（兼容 LLM_WIKI_PATH）")
    parser.add_argument("--blog", help="wang-blogs 仓库路径（默认当前 git 根）")
    parser.add_argument("--map-file", help="映射 JSON 路径（默认 <wiki>/projects/Blog/kb-blog-map.json）")
    parser.add_argument("--report-file", help="报告输出路径（配合 --write，默认 <wiki>/projects/Blog/博客知识库映射.md）")
    parser.add_argument("--write", action="store_true", help="把 Markdown 报告写入知识库 projects/Blog/")
    parser.add_argument("--top", type=int, default=20, help="未发布主题最多显示条数，默认 20")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)

    blog_root = resolve_blog(args.blog)
    if blog_root is None:
        print("未找到 wang-blogs 仓库：请在博客仓库根目录运行，或用 --blog 指定", file=sys.stderr)
        return 2
    wiki_root = resolve_wiki(args.wiki)
    if wiki_root is None:
        print(
            "未找到知识库：请用 --wiki 指定，或设置环境变量 OBSIDIAN_VAULT（兼容 LLM_WIKI_PATH），"
            "约定路径包括 ~/IdeaProjects/llm-wiki、~/Documents/Obsidian/wiki-kb、~/Documents/Obsidian",
            file=sys.stderr,
        )
        return 2

    map_path = Path(args.map_file).expanduser() if args.map_file else (
        wiki_root / "projects" / "Blog" / "kb-blog-map.json"
    )
    report_path = Path(args.report_file).expanduser() if args.report_file else (
        wiki_root / "projects" / "Blog" / "博客知识库映射.md"
    )

    notes, by_stem = load_wiki_notes(wiki_root)
    blogs = load_blogs(blog_root)
    mappings, map_warnings = load_map(map_path)

    report = build_report(
        blog_root, wiki_root, map_path, blogs, notes, by_stem, mappings, map_warnings, args.top
    )

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    markdown = render_markdown(report)
    if args.write:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(markdown + "\n", encoding="utf-8")
        print(f"已写入报告：{report_path}")
    else:
        print(markdown)
    return 0


if __name__ == "__main__":
    sys.exit(main())
