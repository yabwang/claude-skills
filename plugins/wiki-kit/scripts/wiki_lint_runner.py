#!/usr/bin/env python3
"""wiki_lint_runner.py — 运行 llm-wiki 的 wiki_lint.py 与 build_index.py --check。

知识库路径解析见 wiki_common.resolve_wiki（--wiki > OBSIDIAN_VAULT（兼容 LLM_WIKI_PATH）
> 当前目录向上查找 > Obsidian vault 注册表 > 候选目录）。
只读检查，不修改知识库文件。

用法：
  python3 wiki_lint_runner.py
  python3 wiki_lint_runner.py --top 10
  python3 wiki_lint_runner.py --wiki ~/path/to/llm-wiki

退出码：0 成功；2 未找到知识库或无可执行脚本。
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

from wiki_common import resolve_wiki


def run_script(vault: Path, script: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(script), *args],
        cwd=str(vault),
        capture_output=True,
        text=True,
    )


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="运行 llm-wiki 知识库健康检查")
    parser.add_argument("--wiki", help="知识库路径，也可用环境变量 OBSIDIAN_VAULT（兼容 LLM_WIKI_PATH）指定")
    parser.add_argument("--top", type=int, default=20, help="传给 wiki_lint.py 的 --top，默认 20")
    args = parser.parse_args(argv)

    vault = resolve_wiki(args.wiki)
    if vault is None:
        print(
            "未找到知识库：请设置环境变量 OBSIDIAN_VAULT（兼容 LLM_WIKI_PATH）、"
            "用 --wiki 指定，或在 Obsidian 中打开过该库；也可从知识库目录内运行",
            file=sys.stderr,
        )
        return 2

    print(f"# wiki-lint · 库：{vault}")
    ran = 0

    lint = vault / "scripts" / "wiki_lint.py"
    if lint.is_file():
        proc = run_script(vault, lint, "--top", str(max(args.top, 0)))
        print("\n## wiki_lint.py")
        if proc.stdout.strip():
            print(proc.stdout.rstrip())
        if proc.stderr.strip():
            print(proc.stderr.rstrip(), file=sys.stderr)
        if proc.returncode != 0:
            print(f"（wiki_lint.py 退出码 {proc.returncode}）", file=sys.stderr)
        ran += 1
    else:
        print(f"\n## wiki_lint.py\n未找到 {lint}，已跳过")

    build_index = vault / "scripts" / "build_index.py"
    if build_index.is_file():
        proc = run_script(vault, build_index, "--check")
        print("\n## build_index.py --check")
        if proc.stdout.strip():
            print(proc.stdout.rstrip())
        if proc.stderr.strip():
            print(proc.stderr.rstrip(), file=sys.stderr)
        if proc.returncode != 0:
            print(f"（build_index.py 退出码 {proc.returncode}）", file=sys.stderr)
        ran += 1
    else:
        print(f"\n## build_index.py\n未找到 {build_index}，已跳过")

    return 0 if ran else 2


if __name__ == "__main__":
    sys.exit(main())
