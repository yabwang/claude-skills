#!/usr/bin/env python3
"""blog_lint.py — 检查 wang-blogs 的 docs/ai 文章是否符合「AI 文章发布规则」。

在配套的 wang-blogs 仓库根目录运行（或通过 --root 指定）。规则来自仓库 CLAUDE.md：
frontmatter、文章结构、去 AI 化文风、wikilink / 个人知识库 / 本地路径与内部地址限制，
以及 aiSidebar 与 docs/ai/index.md 的导航登记。

默认只检查相对 HEAD 有变更的 docs/ai 文章：
- 新文件按新文章规则做完整检查（strict）
- 存量旧文跳过风格与结构检查，只检查新增行里的禁用项（legacy）

用法：
  python3 blog_lint.py                     # 检查有变更的 docs/ai 文章
  python3 blog_lint.py docs/ai/foo.md      # 检查指定文件
  python3 blog_lint.py --all               # 检查全部 docs/ai 文章
  python3 blog_lint.py --all --strict      # 把全部文章按新文章标准检查
  python3 blog_lint.py --json              # 输出 JSON
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

ALLOWED_FM_KEYS = {"order", "description"}
FORBIDDEN_FM_KEYS = ("type", "id", "created", "updated", "tags", "sources")
CLICHE_WORDS = ("首先", "其次", "综上所述", "值得注意", "赋能", "强大", "颠覆")

EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F]")
BOLD_RE = re.compile(r"\*\*[^\n]+?\*\*|__[^\n]+?__")
WIKILINK_RE = re.compile(r"\[\[[^\]\n]+\]\]")
KB_REF_RE = re.compile(r"llm-wiki|wiki/(?:concepts|topics|sources|entities)\b", re.I)
PATH_OR_INTERNAL_RE = re.compile(
    r"/Users/[A-Za-z0-9._-]+|file://|https?://[^\s)\]>]+\.(?:internal|corp|intranet)(?:[:/]|$|\b)",
    re.I,
)
SECOND_PERSON_RE = re.compile(r"[你您]")
FENCE_RE = re.compile(r"^(\s*)(`{3,}|~{3,})\s*([A-Za-z0-9_+.-]*)\s*$")
INLINE_CODE_RE = re.compile(r"`+[^`\n]*`+")

H2_NUM_RE = re.compile(r"^##\s+([一二三四五六七八九十]+)、\s*(.+?)\s*$")
H2_REF_RE = re.compile(r"^##\s+参考资料\s*$")
H1_RE = re.compile(r"^#\s+\S")
H3_RE = re.compile(r"^###\s+(.+?)\s*$")
H3_NUM_RE = re.compile(r"^(\d+)\.(\d+)\s+\S")

CN_DIGITS = {
    "一": 1,
    "二": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
}


@dataclass
class Issue:
    line: int
    severity: str  # error | warning
    rule: str
    message: str


@dataclass
class FileResult:
    path: str
    mode: str  # strict | legacy
    issues: List[Issue] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)


def cn_to_int(text: str) -> Optional[int]:
    if not text:
        return None
    if text == "十":
        return 10
    if "十" in text:
        left, _, right = text.partition("十")
        if left and left not in CN_DIGITS:
            return None
        if right and right not in CN_DIGITS:
            return None
        tens = CN_DIGITS[left] if left else 1
        ones = CN_DIGITS[right] if right else 0
        return tens * 10 + ones
    if len(text) == 1:
        return CN_DIGITS.get(text)
    return None


def run_git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        text=True,
    )


def find_root(explicit: Optional[str]) -> Optional[Path]:
    if explicit:
        p = Path(explicit).expanduser().resolve()
        return p if p.is_dir() else None
    proc = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        return None
    return Path(proc.stdout.strip())


def strip_inline_code(line: str) -> str:
    return INLINE_CODE_RE.sub(lambda m: " " * len(m.group(0)), line)


def preprocess(text: str):
    """返回 (frontmatter, body_start, masked_lines, code_blocks)。

    masked_lines 与 raw lines 等长：代码块内部与前导 frontmatter 行为 None，
    其余行已去掉行内代码。
    """
    raw_lines = text.splitlines()
    fm: Dict[str, Tuple[int, str]] = {}
    body_start = 0
    if raw_lines and raw_lines[0].strip() == "---":
        end = None
        for j in range(1, len(raw_lines)):
            if raw_lines[j].strip() == "---":
                end = j
                break
        if end is not None:
            for i in range(1, end):
                line = raw_lines[i]
                if not line.strip() or line.lstrip().startswith("#"):
                    continue
                if ":" not in line:
                    continue
                key, _, value = line.partition(":")
                fm[key.strip()] = (i + 1, value.strip().strip('"').strip("'"))
            body_start = end + 1

    masked: List[Optional[str]] = [None] * len(raw_lines)
    code_blocks: List[Tuple[int, str, List[str]]] = []
    in_fence = False
    fence_marker = ""
    fence_len = 0
    fence_lang = ""
    block_start = 0
    block_lines: List[str] = []

    for idx in range(body_start, len(raw_lines)):
        line = raw_lines[idx]
        m = FENCE_RE.match(line)
        if m:
            marker = m.group(2)
            lang = (m.group(3) or "").strip()
            if not in_fence:
                in_fence = True
                fence_marker = marker[0]
                fence_len = len(marker)
                fence_lang = lang
                block_start = idx + 1
                block_lines = []
                masked[idx] = None
                continue
            if marker[0] == fence_marker and len(marker) >= fence_len and not lang:
                code_blocks.append((block_start, fence_lang, block_lines))
                in_fence = False
                masked[idx] = None
                continue
        if in_fence:
            block_lines.append(line)
            masked[idx] = None
        else:
            masked[idx] = strip_inline_code(line)

    if in_fence:
        code_blocks.append((block_start, fence_lang, block_lines))
    return fm, body_start, masked, code_blocks


def has_json_comment(line: str) -> bool:
    in_string = False
    escaped = False
    i = 0
    while i < len(line):
        ch = line[i]
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
        else:
            if ch == '"':
                in_string = True
            elif ch == "/" and i + 1 < len(line) and line[i + 1] in "/*":
                return True
        i += 1
    return False


def web_link_for(root: Path, path: Path) -> Optional[str]:
    try:
        rel = path.resolve().relative_to((root / "docs").resolve())
    except ValueError:
        return None
    web = "/" + rel.with_suffix("").as_posix()
    if web.endswith("/index"):
        web = web[: -len("/index")]
    return web


def check_nav(root: Path, web: str) -> List[Issue]:
    issues: List[Issue] = []
    cfg = root / "docs" / ".vitepress" / "config.ts"
    if cfg.is_file():
        text = cfg.read_text(encoding="utf-8", errors="ignore")
        pat = re.compile(r"['\"`]" + re.escape(web) + r"/?['\"`]")
        if not pat.search(text):
            issues.append(
                Issue(
                    1,
                    "error",
                    "nav/sidebar",
                    f"docs/.vitepress/config.ts 的 aiSidebar 缺少 {web}",
                )
            )
    idx = root / "docs" / "ai" / "index.md"
    if idx.is_file():
        text = idx.read_text(encoding="utf-8", errors="ignore")
        pat = re.compile(
            r"\]\(\s*" + re.escape(web) + r"/?(?:\s+[\"'][^)]*[\"'])?\s*\)"
        )
        if not pat.search(text):
            issues.append(
                Issue(
                    1,
                    "error",
                    "nav/index",
                    f"docs/ai/index.md 缺少指向 {web} 的链接条目",
                )
            )
    return issues


def deny_words_from_cli(values: List[str]) -> List[str]:
    words: List[str] = []
    env_value = os.environ.get("BLOG_LINT_DENY", "")
    raw = list(values) + [env_value]
    for chunk in raw:
        for part in re.split(r"[,，\n]", chunk or ""):
            word = part.strip()
            if word and word not in words:
                words.append(word)
    return words


def ban_checks(line: str, deny_words: List[str]) -> List[Tuple[str, str]]:
    hits: List[Tuple[str, str]] = []
    m = WIKILINK_RE.search(line)
    if m:
        hits.append(("link/wikilink", f"不使用 wikilink：{m.group(0)[:30]}"))
    m = KB_REF_RE.search(line)
    if m:
        hits.append(("content/kb-ref", f"出现个人知识库引用「{m.group(0)}」"))
    m = PATH_OR_INTERNAL_RE.search(line)
    if m:
        hits.append(("content/path", f"出现本地路径或内部地址「{m.group(0)}」"))
    lowered = line.lower()
    for word in deny_words:
        if word.lower() in lowered:
            hits.append(("content/deny", f"命中禁用词「{word}」"))
    return hits


def check_strict(
    rel_path: str, text: str, root: Path, deny_words: List[str]
) -> FileResult:
    result = FileResult(rel_path, "strict")
    issues = result.issues

    fm, body_start, masked, code_blocks = preprocess(text)

    if not fm and body_start == 0:
        issues.append(
            Issue(1, "error", "frontmatter/missing", "缺少 frontmatter（需要 order 与可选 description）")
        )
    else:
        if "order" not in fm:
            issues.append(Issue(1, "error", "frontmatter/order", "frontmatter 缺少 order"))
        else:
            line_no, value = fm["order"]
            if not re.match(r"^\d+$", value):
                issues.append(
                    Issue(line_no, "error", "frontmatter/order", f"order 应为整数，当前为 {value!r}")
                )
        if "description" in fm:
            line_no, value = fm["description"]
            if not value:
                issues.append(
                    Issue(line_no, "error", "frontmatter/description", "description 不能为空")
                )
        for key, (line_no, _value) in fm.items():
            if key not in ALLOWED_FM_KEYS:
                issues.append(
                    Issue(
                        line_no,
                        "error",
                        "frontmatter/extra",
                        f"frontmatter 不应包含 {key}（只允许 order 与可选 description）",
                    )
                )

    h1_lines: List[int] = []
    h2_numbered: List[Tuple[int, int, str, str]] = []  # (idx, num, title, line_no)
    h2_refs: List[Tuple[int, int]] = []  # (idx, line_no)
    h3_items: List[Tuple[int, int, str]] = []  # (idx, line_no, text)
    topic_lines: List[int] = []

    for idx in range(body_start, len(masked)):
        line = masked[idx]
        if line is None:
            continue
        stripped = line.rstrip()
        if H1_RE.match(stripped):
            h1_lines.append(idx + 1)
            continue
        if stripped.startswith("## "):
            m = H2_NUM_RE.match(stripped)
            if m:
                num = cn_to_int(m.group(1))
                h2_numbered.append((idx, num if num is not None else -1, m.group(2), idx + 1))
            elif H2_REF_RE.match(stripped):
                h2_refs.append((idx, idx + 1))
            else:
                issues.append(
                    Issue(
                        idx + 1,
                        "error",
                        "structure/h2",
                        f"二级标题格式不符：应为 `## 一、...` 或 `## 参考资料`，当前为「{stripped[:40]}」",
                    )
                )
            continue
        if stripped.startswith("### "):
            m = H3_RE.match(stripped)
            if m:
                h3_items.append((idx, idx + 1, m.group(1)))
            continue
        if re.match(r"^>\s*主题[：:]", stripped):
            topic_lines.append(idx + 1)

    if len(h1_lines) != 1:
        issues.append(
            Issue(
                h1_lines[0] if h1_lines else 1,
                "error",
                "structure/h1",
                f"文章应只有一个 H1，当前找到 {len(h1_lines)} 个",
            )
        )

    first_h2_idx = None
    if h2_numbered or h2_refs:
        first_h2_idx = min([x[0] for x in h2_numbered] + [x[0] for x in h2_refs])

    if not topic_lines:
        issues.append(
            Issue(1, "error", "structure/topic-line", "缺少 `> 主题：...` 行")
        )
    else:
        t_idx = topic_lines[0] - 1
        if first_h2_idx is not None and t_idx > first_h2_idx:
            issues.append(
                Issue(topic_lines[0], "error", "structure/topic-line", "`> 主题：...` 行应位于首个二级标题之前")
            )
        if len(topic_lines) > 1:
            issues.append(
                Issue(topic_lines[1], "warning", "structure/topic-line", "存在多行 `> 主题：...`")
            )

    if not h2_numbered:
        issues.append(
            Issue(1, "error", "structure/sections", "缺少编号章节（`## 一、...`）")
        )
    else:
        expected = 1
        for idx, num, title, line_no in h2_numbered:
            if num != expected:
                issues.append(
                    Issue(
                        line_no,
                        "error",
                        "structure/numbering",
                        f"章节编号应连续，期望第 {expected} 节，当前为「{title[:20]}」",
                    )
                )
            expected = (num if num > 0 else expected) + 1
        last_idx, last_num, last_title, last_line = h2_numbered[-1]
        if last_title.strip() != "小结":
            issues.append(
                Issue(
                    last_line,
                    "error",
                    "structure/summary",
                    f"最后一个编号章节应为「小结」，当前为「{last_title[:20]}」",
                )
            )
        for ref_idx, ref_line in h2_refs:
            if ref_idx < last_idx:
                issues.append(
                    Issue(ref_line, "error", "structure/references", "`## 参考资料` 应位于「小结」之后")
                )
        if len(h2_refs) > 1:
            issues.append(
                Issue(h2_refs[1][1], "warning", "structure/references", "存在多个 `## 参考资料`")
            )

    # 三级标题编号与所属章节的匹配
    current_section_num = None
    section_events = [(idx, num) for idx, num, _t, _l in h2_numbered]
    section_events.sort()
    s_pos = 0
    for idx, line_no, text in h3_items:
        while s_pos < len(section_events) and section_events[s_pos][0] < idx:
            current_section_num = section_events[s_pos][1]
            s_pos += 1
        m = H3_NUM_RE.match(text)
        if not m:
            issues.append(
                Issue(line_no, "warning", "structure/h3", "三级标题建议使用 `### 1.1 ...` 格式")
            )
        elif current_section_num and current_section_num > 0:
            major = int(m.group(1))
            if major != current_section_num:
                issues.append(
                    Issue(
                        line_no,
                        "warning",
                        "structure/h3",
                        f"三级标题编号 {major}.{m.group(2)} 与所属章节编号 {current_section_num} 不匹配",
                    )
                )

    for idx in range(body_start, len(masked)):
        line = masked[idx]
        if line is None:
            continue
        line_no = idx + 1
        if BOLD_RE.search(line):
            issues.append(
                Issue(line_no, "error", "style/bold", "不使用加粗（**...** 或 __...__）")
            )
        m = EMOJI_RE.search(line)
        if m:
            issues.append(Issue(line_no, "error", "style/emoji", f"出现 emoji：{m.group(0)}"))
        if SECOND_PERSON_RE.search(line):
            issues.append(
                Issue(line_no, "error", "style/second-person", "出现第二人称（你/您）")
            )
        for token in CLICHE_WORDS:
            if token in line:
                issues.append(
                    Issue(line_no, "error", "style/cliche", f"出现套话「{token}」")
                )
        for rule, message in ban_checks(line, deny_words):
            issues.append(Issue(line_no, "error", rule, message))

    for start_line_no, lang, lines in code_blocks:
        if lang.lower() != "json":
            continue
        for offset, line in enumerate(lines):
            if has_json_comment(line):
                issues.append(
                    Issue(
                        start_line_no + offset,
                        "error",
                        "code/json-comment",
                        "JSON 代码块中不能包含注释",
                    )
                )

    web = web_link_for(root, root / rel_path)
    if web:
        issues.extend(check_nav(root, web))

    return result


def added_line_numbers(root: Path, rel_path: str) -> List[int]:
    proc = run_git(root, "diff", "-U0", "HEAD", "--", rel_path)
    if proc.returncode != 0:
        return []
    numbers: List[int] = []
    cur = 0
    for line in proc.stdout.splitlines():
        if line.startswith("@@"):
            m = re.search(r"\+(\d+)", line)
            if m:
                cur = int(m.group(1))
            continue
        if line.startswith("+") and not line.startswith("+++"):
            numbers.append(cur)
            cur += 1
        elif line.startswith(" "):
            cur += 1
    return numbers


def check_legacy(
    rel_path: str, text: str, root: Path, deny_words: List[str]
) -> FileResult:
    result = FileResult(rel_path, "legacy")
    _fm, _body_start, masked, _blocks = preprocess(text)
    added = added_line_numbers(root, rel_path)
    result.notes.append("存量旧文：跳过风格与结构检查，只检查新增行禁用项")
    if not added:
        result.notes.append("相对 HEAD 没有新增行")
        return result
    for line_no in added:
        idx = line_no - 1
        if idx < 0 or idx >= len(masked):
            continue
        line = masked[idx]
        if line is None:
            continue
        for rule, message in ban_checks(line, deny_words):
            result.issues.append(Issue(line_no, "error", rule, message))
    return result


def exists_in_head(root: Path, rel_path: str) -> bool:
    proc = run_git(root, "cat-file", "-e", f"HEAD:{rel_path}")
    return proc.returncode == 0


def collect_changed(root: Path) -> List[str]:
    files = set()
    proc = run_git(root, "diff", "--name-only", "HEAD", "--", "docs/ai")
    if proc.returncode == 0:
        files.update(proc.stdout.splitlines())
    proc = run_git(root, "ls-files", "--others", "--exclude-standard", "--", "docs/ai")
    if proc.returncode == 0:
        files.update(proc.stdout.splitlines())
    if proc.returncode != 0 and not files:
        # 无 HEAD（空仓库）时至少覆盖未跟踪文件
        pass
    return sorted(files)


def collect_all(root: Path) -> List[str]:
    base = root / "docs" / "ai"
    out = []
    for path in sorted(base.rglob("*.md")):
        if path.name == "index.md":
            continue
        out.append(path.relative_to(root).as_posix())
    return out


def collect_paths(root: Path, raw_paths: List[str]) -> Tuple[List[str], List[str]]:
    files: List[str] = []
    errors: List[str] = []
    ai_dir = (root / "docs" / "ai").resolve()
    for raw in raw_paths:
        p = Path(raw).expanduser()
        if not p.is_absolute():
            cwd_candidate = (Path.cwd() / p)
            p = cwd_candidate if cwd_candidate.exists() else (root / p)
        p = p.resolve()
        candidates = []
        if p.is_dir():
            candidates = [x for x in sorted(p.rglob("*.md")) if x.name != "index.md"]
        elif p.is_file():
            candidates = [p]
        else:
            errors.append(f"路径不存在：{raw}")
            continue
        for item in candidates:
            try:
                rel = item.relative_to(root).as_posix()
            except ValueError:
                errors.append(f"文件不在仓库内：{raw}")
                continue
            if not str(item).startswith(str(ai_dir)):
                errors.append(f"目标文章应位于 docs/ai/ 下：{raw}")
                continue
            files.append(rel)
    return sorted(set(files)), errors


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="检查 wang-blogs docs/ai 文章是否符合 AI 文章发布规则"
    )
    parser.add_argument("paths", nargs="*", help="指定要检查的文件或目录（默认检查相对 HEAD 有变更的文章）")
    parser.add_argument("--root", help="wang-blogs 仓库根目录（默认从当前目录向上找 git 根）")
    parser.add_argument("--all", action="store_true", help="检查 docs/ai 下全部文章（不含 index.md）")
    parser.add_argument("--strict", action="store_true", help="对全部目标按新文章标准检查，忽略存量旧文豁免")
    parser.add_argument("--deny", action="append", default=[], help="追加禁用词，可重复或用逗号分隔")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)

    root = find_root(args.root)
    if root is None or not (root / "docs" / "ai").is_dir():
        print("未找到 wang-blogs 仓库：请在博客仓库根目录运行，或用 --root 指定", file=sys.stderr)
        return 2

    deny_words = deny_words_from_cli(args.deny)

    if args.paths:
        rel_paths, path_errors = collect_paths(root, args.paths)
        if path_errors:
            for err in path_errors:
                print(err, file=sys.stderr)
            return 2
    elif args.all:
        rel_paths = collect_all(root)
    else:
        rel_paths = [
            p for p in collect_changed(root)
            if p.endswith(".md") and Path(p).name != "index.md"
        ]

    existing = [p for p in rel_paths if (root / p).is_file()]
    results: List[FileResult] = []
    for rel in existing:
        text = (root / rel).read_text(encoding="utf-8", errors="ignore")
        legacy = (not args.strict) and exists_in_head(root, rel)
        if legacy:
            results.append(check_legacy(rel, text, root, deny_words))
        else:
            results.append(check_strict(rel, text, root, deny_words))

    error_count = sum(
        1 for r in results for i in r.issues if i.severity == "error"
    )
    warning_count = sum(
        1 for r in results for i in r.issues if i.severity == "warning"
    )

    if args.json:
        payload = {
            "root": str(root),
            "result_counts": {
                "files": len(results),
                "errors": error_count,
                "warnings": warning_count,
            },
            "files": [
                {
                    "path": r.path,
                    "mode": r.mode,
                    "notes": r.notes,
                    "issues": [
                        {
                            "line": i.line,
                            "severity": i.severity,
                            "rule": i.rule,
                            "message": i.message,
                        }
                        for i in r.issues
                    ],
                }
                for r in results
            ],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"blog-lint · 仓库：{root}")
        if not results:
            print("没有需要检查的 docs/ai 文章（相对 HEAD 无变更；可用 --all 检查全部）")
            return 0
        print(f"检查 {len(results)} 个文件")
        print("")
        for r in results:
            tag = "旧文" if r.mode == "legacy" else "新文"
            status = "通过" if not any(i.severity == "error" for i in r.issues) else "存在错误"
            print(f"{r.path} [{tag}] {status}")
            for note in r.notes:
                print(f"  note: {note}")
            for i in r.issues:
                label = "ERROR" if i.severity == "error" else "WARN"
                print(f"  L{i.line} [{label}] {i.rule}: {i.message}")
            print("")
        print(f"汇总：{error_count} 个错误，{warning_count} 个警告（检查 {len(results)} 个文件）")

    return 1 if error_count else 0


if __name__ == "__main__":
    sys.exit(main())
