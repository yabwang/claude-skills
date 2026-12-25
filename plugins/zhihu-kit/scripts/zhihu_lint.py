#!/usr/bin/env python3
# zhihu_lint.py — 检查知乎版 Markdown 是否符合知乎发布规范。
# 规则、关键词与用户可见提示文案统一位于 ../config/zhihu-kit.json。

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = PLUGIN_ROOT / "config" / "zhihu-kit.json"

with CONFIG_PATH.open(encoding="utf-8") as _fh:
    CONFIG: Dict[str, Any] = json.load(_fh)

LINT = CONFIG["lint"]
MSG = LINT["messages"]
STRUCT = LINT["structure"]
PATTERNS = LINT["patterns"]
STYLE = LINT["style"]

SUMMARY_TITLE = STRUCT["summary_title"]
EXTENDED_TITLE = STRUCT["extended_title"]
REFERENCES_TITLE = STRUCT["references_title"]
TAIL_TITLES = (EXTENDED_TITLE, REFERENCES_TITLE)
LEAD_REQUIRED_ROWS = STRUCT["lead_required_rows"]
CN_DIGITS = STRUCT["cn_digits"]
CN_TEN = STRUCT["cn_ten"]

H1_RE = re.compile(r"^#\s+\S")
FENCE_RE = re.compile(r"^(\s*)(`{3,}|~{3,})\s*([A-Za-z0-9_+.-]*)\s*$")
INLINE_CODE_RE = re.compile(r"`+[^`\n]*`+")
BOLD_RE = re.compile(r"\*\*[^\n]+?\*\*|__[^\n]+?__")
WIKILINK_RE = re.compile(r"\[\[[^\]\n]+\]\]")
H2_NUM_RE = re.compile(PATTERNS["h2_numbered"])
H3_NUM_RE = re.compile(PATTERNS["h3_numbered"])
CAPTION_RE = re.compile(PATTERNS["caption"])
IMAGE_RE = re.compile(PATTERNS["image"])
TOPIC_RE = re.compile(PATTERNS["topic_line"])
SECOND_PERSON_RE = re.compile(PATTERNS["second_person"])
LINK_RE = re.compile(
    r"(?<!!)\[([^\]\n]+)\]\(\s*([^)\s]+)(?:\s+[\"'][^\"']*[\"'])?\s*\)"
)
KB_REF_RE = re.compile("|".join(STYLE["forbidden_kb"]), re.I)
INTERNAL_PATH_RE = re.compile(STYLE["internal_path"], re.I)
TABLE_SEPARATOR_CELL_RE = re.compile(r"^:?-{3,}:?$")
ALLOWED_SCHEME_RE = re.compile(r"^(?:https?://|mailto:|#)", re.I)
ALLOWED_IMAGE_SRC_RE = re.compile(r"^(?:https?://|(?:\./)?assets/)", re.I)
CLICHE_WORDS = STYLE["cliche_words"]
EMOJI_RANGES = []
for _range in STYLE["emoji_ranges"]:
    _lo, _, _hi = _range.partition("-")
    EMOJI_RANGES.append((int(_lo, 16), int(_hi, 16)))


@dataclass
class Issue:
    line: int
    severity: str  # error | warning
    rule: str
    message: str


def cn_to_int(text: str) -> Optional[int]:
    if not text:
        return None
    if text == CN_TEN:
        return 10
    if CN_TEN in text:
        left, _, right = text.partition(CN_TEN)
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


def strip_inline_code(line: str) -> str:
    # 保留列宽，避免行内代码影响后续匹配位置
    return INLINE_CODE_RE.sub(lambda m: " " * len(m.group(0)), line)


def preprocess(
    text: str,
) -> Tuple[bool, int, List[Optional[str]], List[Tuple[int, str, List[str]]], Optional[int]]:
    # 返回 (has_frontmatter, body_start, masked_lines, code_blocks, unclosed_fence_line)
    raw_lines = text.splitlines()
    has_frontmatter = False
    body_start = 0
    if raw_lines and raw_lines[0].strip() == "---":
        end = None
        for j in range(1, min(len(raw_lines), 41)):
            if raw_lines[j].strip() == "---":
                end = j
                break
        if end is not None and any(":" in raw_lines[k] for k in range(1, end)):
            has_frontmatter = True
            body_start = end + 1

    masked: List[Optional[str]] = [None] * len(raw_lines)
    code_blocks: List[Tuple[int, str, List[str]]] = []
    unclosed: Optional[int] = None
    in_fence = False
    fence_char = ""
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
                fence_char = marker[0]
                fence_len = len(marker)
                fence_lang = lang
                block_start = idx + 1
                block_lines = []
                masked[idx] = None
                continue
            if marker[0] == fence_char and len(marker) >= fence_len and not lang:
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
        unclosed = block_start
        code_blocks.append((block_start, fence_lang, block_lines))

    return has_frontmatter, body_start, masked, code_blocks, unclosed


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


def find_emoji(line: str) -> Optional[str]:
    for ch in line:
        cp = ord(ch)
        for lo, hi in EMOJI_RANGES:
            if lo <= cp <= hi:
                return ch
    return None


def split_table_row(line: str) -> List[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [cell.strip() for cell in s.split("|")]


def is_table_separator(cells: Sequence[str]) -> bool:
    non_empty = [c for c in cells if c]
    return bool(non_empty) and all(TABLE_SEPARATOR_CELL_RE.match(c) for c in non_empty)


def ban_checks(line: str, deny_words: Sequence[str]) -> List[Tuple[str, str]]:
    hits: List[Tuple[str, str]] = []
    m = WIKILINK_RE.search(line)
    if m:
        hits.append(("link/wikilink", MSG["link.wikilink"].format(token=m.group(0)[:30])))
    m = KB_REF_RE.search(line)
    if m:
        hits.append(("content/kb-ref", MSG["content.kb-ref"].format(token=m.group(0)[:30])))
    m = INTERNAL_PATH_RE.search(line)
    if m:
        hits.append(("content/path", MSG["content.path"].format(token=m.group(0)[:60])))
    lowered = line.lower()
    for word in deny_words:
        if word and word.lower() in lowered:
            hits.append(("content/deny", MSG["content.deny"].format(word=word)))
    return hits


def check_text(text: str, deny_words: Sequence[str] = ()) -> List[Issue]:
    issues: List[Issue] = []
    raw_lines = text.splitlines()
    if not raw_lines or not text.strip():
        issues.append(Issue(1, "error", "file/empty", MSG["file.empty"]))
        return issues

    has_fm, body_start, masked, code_blocks, unclosed = preprocess(text)
    if has_fm:
        issues.append(Issue(1, "error", "structure/frontmatter", MSG["structure.frontmatter"]))

    h1_indices: List[int] = []
    numbered: List[Tuple[int, Optional[int], str]] = []
    tails: List[Tuple[int, str]] = []
    h3_items: List[Tuple[int, str]] = []
    topic_indices: List[int] = []
    first_content_idx: Optional[int] = None

    for idx in range(body_start, len(raw_lines)):
        line = masked[idx]
        if line is None:
            continue
        stripped = line.rstrip()
        if not stripped.strip():
            continue
        if first_content_idx is None:
            first_content_idx = idx
        if H1_RE.match(stripped):
            h1_indices.append(idx)
            continue
        if stripped.startswith("## "):
            m = H2_NUM_RE.match(stripped)
            if m:
                numbered.append((idx, cn_to_int(m.group(1)), m.group(2).strip()))
            else:
                title = stripped[3:].strip()
                if title in TAIL_TITLES:
                    tails.append((idx, title))
                else:
                    issues.append(
                        Issue(
                            idx + 1,
                            "error",
                            "structure/h2",
                            MSG["structure.h2"].format(title=stripped[:48]),
                        )
                    )
            continue
        if stripped.startswith("### "):
            h3_items.append((idx, stripped[4:].strip()))
            continue
        if TOPIC_RE.match(stripped):
            topic_indices.append(idx)

    # H1 数量与位置
    if len(h1_indices) != 1:
        issues.append(
            Issue(
                (h1_indices[0] + 1) if h1_indices else 1,
                "error",
                "structure/h1",
                MSG["structure.h1"].format(count=len(h1_indices)),
            )
        )
    elif first_content_idx is not None and h1_indices[0] != first_content_idx:
        issues.append(
            Issue(
                h1_indices[0] + 1,
                "error",
                "structure/h1-position",
                MSG["structure.h1-position"].format(line=h1_indices[0] + 1),
            )
        )

    h2_indices = [x[0] for x in numbered] + [x[0] for x in tails]
    first_h2_idx = min(h2_indices) if h2_indices else len(raw_lines)

    # 主题引用
    if not topic_indices:
        issues.append(Issue(1, "error", "structure/topic-missing", MSG["structure.topic-missing"]))
    else:
        if topic_indices[0] > first_h2_idx:
            issues.append(
                Issue(
                    topic_indices[0] + 1,
                    "error",
                    "structure/topic-position",
                    MSG["structure.topic-position"],
                )
            )
        if len(topic_indices) > 1:
            issues.append(
                Issue(
                    topic_indices[1] + 1,
                    "warning",
                    "structure/topic-multiple",
                    MSG["structure.topic-multiple"],
                )
            )

    # 导读表格（首个二级标题前）
    lead_rows: List[str] = []
    saw_table = False
    for idx in range(body_start, first_h2_idx):
        line = masked[idx]
        if line is None or "|" not in line:
            continue
        cells = split_table_row(line)
        if is_table_separator(cells):
            saw_table = True
            continue
        if cells:
            lead_rows.append(cells[0])
            saw_table = True

    lead_line = (topic_indices[0] + 1) if topic_indices else (body_start + 1)
    if not saw_table:
        issues.append(Issue(lead_line, "error", "structure/lead-missing", MSG["structure.lead-missing"]))
    else:
        for row in LEAD_REQUIRED_ROWS:
            if row not in lead_rows:
                issues.append(
                    Issue(
                        lead_line,
                        "error",
                        "structure/lead-row",
                        MSG["structure.lead-row"].format(row=row),
                    )
                )

    # 编号章节与尾部标题
    last_numbered_idx = -1
    if not numbered:
        issues.append(Issue(1, "error", "structure/sections", MSG["structure.sections"]))
    else:
        expected = 1
        for idx, num, title in numbered:
            if num != expected:
                issues.append(
                    Issue(
                        idx + 1,
                        "error",
                        "structure/numbering",
                        MSG["structure.numbering"].format(expected=expected, title=title[:24]),
                    )
                )
            expected = (num if num is not None and num > 0 else expected) + 1
        last_idx, _last_num, last_title = numbered[-1]
        if last_title != SUMMARY_TITLE:
            issues.append(
                Issue(
                    last_idx + 1,
                    "error",
                    "structure/summary",
                    MSG["structure.summary"].format(
                        title=SUMMARY_TITLE, actual=last_title[:24]
                    ),
                )
            )
        last_numbered_idx = last_idx

    seen_tail: Dict[str, int] = {}
    for idx, title in tails:
        if idx < last_numbered_idx:
            issues.append(
                Issue(
                    idx + 1,
                    "error",
                    "structure/tail",
                    MSG["structure.tail"].format(title=title),
                )
            )
        if title in seen_tail:
            issues.append(
                Issue(
                    idx + 1,
                    "warning",
                    "structure/tail-duplicate",
                    MSG["structure.tail-duplicate"].format(title=title),
                )
            )
        else:
            seen_tail[title] = idx
    if (
        EXTENDED_TITLE in seen_tail
        and REFERENCES_TITLE in seen_tail
        and seen_tail[REFERENCES_TITLE] < seen_tail[EXTENDED_TITLE]
    ):
        issues.append(
            Issue(
                seen_tail[EXTENDED_TITLE] + 1,
                "error",
                "structure/tail-order",
                MSG["structure.tail-order"].format(
                    first=REFERENCES_TITLE, second=EXTENDED_TITLE
                ),
            )
        )

    # 三级标题编号与所属章节匹配
    section_events = sorted((idx, num) for idx, num, _title in numbered)
    current_section: Optional[int] = None
    s_pos = 0
    for idx, text in sorted(h3_items):
        while s_pos < len(section_events) and section_events[s_pos][0] < idx:
            current_section = section_events[s_pos][1]
            s_pos += 1
        if idx > last_numbered_idx:
            continue
        m = H3_NUM_RE.match(text)
        if not m:
            issues.append(Issue(idx + 1, "warning", "structure/h3-format", MSG["structure.h3-format"]))
        elif current_section is not None and current_section > 0:
            major = int(m.group(1))
            if major != current_section:
                issues.append(
                    Issue(
                        idx + 1,
                        "warning",
                        "structure/h3-mismatch",
                        MSG["structure.h3-mismatch"].format(
                            major=major, minor=m.group(2), section=current_section
                        ),
                    )
                )

    # 行级文风、禁用项、链接、图片
    images: List[Tuple[int, str, str]] = []
    captions: List[Tuple[int, int]] = []
    for idx in range(body_start, len(raw_lines)):
        line = masked[idx]
        if line is None:
            continue
        line_no = idx + 1
        if BOLD_RE.search(line):
            issues.append(Issue(line_no, "error", "style/bold", MSG["style.bold"]))
        emoji = find_emoji(line)
        if emoji:
            issues.append(
                Issue(line_no, "error", "style/emoji", MSG["style.emoji"].format(token=emoji))
            )
        if SECOND_PERSON_RE.search(line):
            issues.append(
                Issue(line_no, "error", "style/second-person", MSG["style.second-person"])
            )
        for token in CLICHE_WORDS:
            if token in line:
                issues.append(
                    Issue(
                        line_no,
                        "error",
                        "style/cliche",
                        MSG["style.cliche"].format(token=token),
                    )
                )
        for rule, message in ban_checks(line, deny_words):
            issues.append(Issue(line_no, "error", rule, message))

        for m in LINK_RE.finditer(line):
            target = m.group(2).strip()
            if not ALLOWED_SCHEME_RE.match(target):
                issues.append(
                    Issue(
                        line_no,
                        "error",
                        "link/local",
                        MSG["link.local"].format(target=target[:80]),
                    )
                )

        for m in IMAGE_RE.finditer(line):
            alt = m.group(1).strip()
            src = m.group(2).strip()
            images.append((idx, alt, src))
            if not alt:
                issues.append(Issue(line_no, "warning", "image/alt", MSG["image.alt"]))
            if not ALLOWED_IMAGE_SRC_RE.match(src):
                issues.append(
                    Issue(
                        line_no,
                        "error",
                        "image/path",
                        MSG["image.path"].format(target=src[:80]),
                    )
                )

    # 图片图注
    for idx, _alt, _src in images:
        j = idx + 1
        caption_match = None
        caption_idx = -1
        while j < len(raw_lines):
            candidate_line = masked[j]
            if candidate_line is None:
                break
            candidate = candidate_line.strip()
            if candidate:
                m = CAPTION_RE.match(candidate)
                if m:
                    caption_match = m
                    caption_idx = j
                break
            j += 1
        if caption_match is None:
            issues.append(Issue(idx + 1, "error", "image/caption", MSG["image.caption"]))
        else:
            captions.append((caption_idx, int(caption_match.group(1))))

    for pos, (idx, num) in enumerate(captions, start=1):
        if num != pos:
            issues.append(
                Issue(
                    idx + 1,
                    "warning",
                    "caption/numbering",
                    MSG["caption.numbering"].format(expected=pos, actual=num),
                )
            )

    # 代码块检查
    for fence_line, lang, lines in code_blocks:
        if not lang:
            issues.append(Issue(fence_line, "warning", "code/lang", MSG["code.lang"]))
        if lang.lower() == "json":
            for offset, code_line in enumerate(lines):
                if has_json_comment(code_line):
                    issues.append(
                        Issue(
                            fence_line + 1 + offset,
                            "error",
                            "code/json-comment",
                            MSG["code.json-comment"],
                        )
                    )
    if unclosed is not None:
        issues.append(Issue(unclosed, "error", "code/unclosed", MSG["code.unclosed"]))

    issues.sort(key=lambda item: (item.line, 0 if item.severity == "error" else 1, item.rule))
    return issues


def deny_words_from_cli(values: Sequence[str]) -> List[str]:
    words: List[str] = []
    env_value = os.environ.get("ZHIHU_LINT_DENY", "")
    for chunk in list(values) + [env_value]:
        for part in re.split(r"[,\n]", chunk or ""):
            word = part.strip()
            if word and word not in words:
                words.append(word)
    return words


def resolve_targets(raw_paths: Sequence[str]) -> Tuple[List[Path], List[str]]:
    errors: List[str] = []
    files: List[Path] = []
    if raw_paths:
        for raw in raw_paths:
            p = Path(raw).expanduser().resolve()
            if not p.exists():
                errors.append(MSG["cli.missing"].format(path=raw))
                continue
            if p.is_dir():
                matches = sorted(p.rglob("*-zhihu.md"))
                if not matches:
                    errors.append(MSG["cli.no-zhihu-files"].format(path=raw))
                files.extend(matches)
            elif p.is_file():
                if p.suffix.lower() != ".md":
                    errors.append(MSG["cli.not-markdown"].format(path=raw))
                else:
                    files.append(p)
            else:
                errors.append(MSG["cli.missing"].format(path=raw))
    else:
        cwd = Path.cwd()
        candidates: List[Path] = []
        blog_dir = cwd / "projects" / "Blog"
        if blog_dir.is_dir():
            candidates.extend(sorted(blog_dir.glob("*-zhihu.md")))
        candidates.extend(sorted(cwd.glob("*-zhihu.md")))
        files = candidates
        if not files:
            errors.append(MSG["cli.no-targets"])

    seen = set()
    unique: List[Path] = []
    for f in files:
        rp = f.resolve()
        if rp not in seen:
            seen.add(rp)
            unique.append(rp)
    return unique, errors


def display_path(path: Path) -> str:
    try:
        return path.relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        return str(path)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=MSG["cli.description"])
    parser.add_argument("paths", nargs="*", help=MSG["cli.paths"])
    parser.add_argument("--deny", action="append", default=[], help=MSG["cli.deny"])
    parser.add_argument("--json", action="store_true", help=MSG["cli.json"])
    args = parser.parse_args(argv)

    files, errors = resolve_targets(args.paths)
    if errors:
        for err in errors:
            print(err, file=sys.stderr)
        return 2

    deny_words = deny_words_from_cli(args.deny)
    results: List[Dict[str, Any]] = []
    error_count = 0
    warning_count = 0
    for path in files:
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError as exc:
            message = MSG["cli.read-error"].format(path=display_path(path), error=exc)
            print(message, file=sys.stderr)
            return 2
        issues = check_text(text, deny_words)
        errs = sum(1 for i in issues if i.severity == "error")
        warns = sum(1 for i in issues if i.severity == "warning")
        error_count += errs
        warning_count += warns
        results.append(
            {
                "path": display_path(path),
                "status": "fail" if errs else "pass",
                "issues": [
                    {
                        "line": i.line,
                        "severity": i.severity,
                        "rule": i.rule,
                        "message": i.message,
                    }
                    for i in issues
                ],
            }
        )

    if args.json:
        payload = {
            "files": len(results),
            "errors": error_count,
            "warnings": warning_count,
            "results": results,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(MSG["cli.title"].format(count=len(results)))
        for r in results:
            status = MSG["cli.fail"] if r["status"] == "fail" else MSG["cli.pass"]
            print(f"{r['path']} [{status}]")
            for issue in r["issues"]:
                label = "ERROR" if issue["severity"] == "error" else "WARN"
                print(f"  L{issue['line']} [{label}] {issue['rule']}: {issue['message']}")
        print(
            MSG["cli.summary"].format(
                errors=error_count, warnings=warning_count, count=len(results)
            )
        )

    return 1 if error_count else 0


if __name__ == "__main__":
    sys.exit(main())
