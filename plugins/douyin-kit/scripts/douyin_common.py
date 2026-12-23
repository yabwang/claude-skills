#!/usr/bin/env python3
"""douyin-kit 公共工具：配置加载、模板读取与 JSON 输出。"""

import json
import os


def plugin_root():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_config():
    path = os.path.join(plugin_root(), "config", "douyin-kit.json")
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def read_template(name):
    path = os.path.join(plugin_root(), "templates", name)
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def emit(payload, exit_code=0):
    print(json.dumps(payload, ensure_ascii=False))
    return exit_code


def fail(code, exit_code=1, **extra):
    payload = {"ok": False, "error": code}
    payload.update(extra)
    return emit(payload, exit_code)
