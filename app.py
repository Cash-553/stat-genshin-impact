# -*- coding: utf-8 -*-
"""StatGI（新版）· 唯一入口 —— 负责把各层路径摆好，然后交给 ui/main.py"""
import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
for _sub in ("core", "services", "ui", "updater"):
    _p = os.path.join(ROOT, _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)


def main():
    spec = importlib.util.spec_from_file_location(
        "statgi_ui_main", os.path.join(ROOT, "ui", "main.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.main()


if __name__ == "__main__":
    sys.exit(main())
