# -*- coding: utf-8 -*-
"""插件元信息读取（版本号），供 main.py 与 webapi.py 共用。

原先 main.py 与 webapi.py 各写了一份读 metadata.yaml 的实现，收敛到此处，
避免两处漂移。
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional


def read_plugin_version(plugin_dir: Optional[Path] = None) -> str:
    """Read version from metadata.yaml; return "unknown" when unavailable."""
    try:
        import yaml

        base = Path(plugin_dir) if plugin_dir else Path(__file__).resolve().parent.parent
        meta_path = base / "metadata.yaml"
        if meta_path.exists():
            with open(meta_path, "r", encoding="utf-8") as f:
                meta = yaml.safe_load(f) or {}
            v = str(meta.get("version", "")).strip()
            if v:
                return v
    except Exception:
        pass
    return "unknown"
