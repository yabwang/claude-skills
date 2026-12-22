#!/usr/bin/env python3
"""wiki_common.py — 解析 llm-wiki 知识库路径（供 wiki-kit 脚本共用）。

解析顺序：--wiki 参数 > 环境变量 OBSIDIAN_VAULT（兼容 LLM_WIKI_PATH）>
当前目录向上查找 > Obsidian vault 注册表（macOS）> 常见候选目录。
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import List, Optional

WIKI_CANDIDATES = [
    Path.home() / "IdeaProjects" / "llm-wiki",
    Path.home() / "Documents" / "Obsidian" / "wiki-kb",
    Path.home() / "Documents" / "Obsidian",
]
OBSIDIAN_REGISTRY = Path.home() / "Library" / "Application Support" / "obsidian" / "obsidian.json"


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


def resolve_wiki(arg_value: Optional[str] = None) -> Optional[Path]:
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
