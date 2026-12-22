#!/usr/bin/env python3
"""resolve_wiki.py — 解析本机 llm-wiki 库路径并打印，供 wiki-kit 命令与技能使用。

解析顺序：--wiki 参数 > 环境变量 OBSIDIAN_VAULT（兼容 LLM_WIKI_PATH）>
当前目录向上查找 > Obsidian vault 注册表（macOS）> 常见候选目录。

用法：
  python3 resolve_wiki.py
  python3 resolve_wiki.py --wiki ~/path/to/llm-wiki

退出码：0 成功并打印路径；2 未找到知识库。
"""
from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from wiki_common import resolve_wiki


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="解析 llm-wiki 知识库路径")
    parser.add_argument("--wiki", help="显式指定知识库路径")
    args = parser.parse_args(argv)
    vault = resolve_wiki(args.wiki)
    if vault is None:
        print(
            "未找到知识库：请设置环境变量 OBSIDIAN_VAULT（兼容 LLM_WIKI_PATH）、"
            "用 --wiki 指定，或在 Obsidian 中打开过该库；也可从知识库目录内运行",
            file=sys.stderr,
        )
        return 2
    print(vault)
    return 0


if __name__ == "__main__":
    sys.exit(main())
