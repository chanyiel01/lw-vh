"""配置：
- config.json：第一次启动时从原系统文件夹复制一份（只读复制，原文件夹不做任何改动）；之后本程序只读不写。
- lewei.json：本应用自己的设置（端口、是否允许写回业务表等），不存在时自动生成。
"""
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config.json"
SETTINGS = ROOT / "lewei.json"
DEFAULTS = {
    "port": 8888,
    "allow_write": False,          # False = 风险机遇等操作只记在本应用 data/ 下（演示），不写 t_ro_case
    "old_root": "",                # 原系统文件夹（留空自动找）
    "cache_seconds": 60,
}
OLD_CANDIDATES = [
    ROOT.parent / "erp8888.20261121",
    Path(r"C:\Users\Administrator\Desktop\8888\erp8888.20261121"),
    Path(r"F:\vh.system\erp8888.20261121"),
]


def settings():
    if not SETTINGS.exists():
        SETTINGS.write_text(json.dumps(DEFAULTS, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        s = json.loads(SETTINGS.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        s = {}
    out = dict(DEFAULTS)
    out.update(s or {})
    return out


def old_roots():
    s = settings()
    c = [Path(s["old_root"])] if s.get("old_root") else []
    return c + OLD_CANDIDATES


def ensure_config():
    """→ (config 路径, 来源说明)。已有就直接用；没有就从原系统复制一次。"""
    if CONFIG.exists():
        return CONFIG, "本地 config.json"
    for r in old_roots():
        src = r / "config.json"
        try:
            if src.is_file():
                shutil.copy2(src, CONFIG)       # 只读取源文件
                return CONFIG, "首次从 %s 复制" % src
        except Exception:  # noqa: BLE001
            continue
    raise SystemExit("找不到 config.json：请把原系统的 config.json 复制到 %s" % ROOT)


_CFG = {"m": None, "data": None}


def config():
    p, _ = ensure_config()
    m = p.stat().st_mtime
    if _CFG["m"] != m:
        _CFG["data"] = json.loads(p.read_text(encoding="utf-8"))
        _CFG["m"] = m
    return _CFG["data"]
