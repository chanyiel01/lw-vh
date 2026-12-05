"""原系统后端引擎：每次启动把原系统代码「只读复制」到 lewei-vh/engine，再在本进程里加载它的接口。

- 原系统文件夹只读，不写任何文件（复制方向：原系统 → engine）。
- 不调用原系统 app.main()，所以 6 个后台定时任务不会在 lewei-vh 里运行（交给原系统）。
- 找不到原系统时，沿用上一次复制好的 engine（离线也能启动）。
"""
import os
import shutil
import sys
import time
from pathlib import Path

from . import config as C

ENGINE = C.ROOT / "engine"
SKIP_DIRS = {".git", ".venv", "venv", "env", "__pycache__", "logs", "data", "exports", "tests", "node_modules",
             "target", ".idea", ".vscode", ".pytest_cache", "lewei-vh"}
SKIP_EXT = {".pyc", ".pyo", ".log", ".zip", ".bak", ".tmp"}
KEEP_TOP = {"config.json", "data", "logs", ".lv_source"}       # engine 里自己的东西，镜像时不删


def source():
    for r in C.old_roots():
        try:
            if (r / "app.py").is_file() and (r / "core").is_dir() and r.resolve() != C.ROOT.resolve():
                return r.resolve()
        except OSError:
            continue
    return None


def _wanted(src):
    out = {}
    for d, dirs, files in os.walk(src):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not x.startswith(".")]
        rel = Path(d).relative_to(src)
        for f in files:
            if Path(f).suffix.lower() in SKIP_EXT:
                continue
            if rel == Path(".") and f == "config.json":      # 根目录 config.json 用 lewei-vh 自己那份
                continue
            out[rel / f] = Path(d) / f
    return out


def sync(log=print):
    """→ (来源路径或 None, 复制文件数, 删除文件数)"""
    src = source()
    ENGINE.mkdir(exist_ok=True)
    if src is None:
        if not (ENGINE / "app.py").is_file():
            raise SystemExit("找不到原系统代码（需要 app.py 和 core 文件夹）。请在 lewei.json 的 old_root 写上原系统文件夹路径。")
        log("[engine] 没找到原系统文件夹，沿用上次复制的 engine")
        return None, 0, 0
    want = _wanted(src)
    n_cp = n_rm = 0
    for rel, s in want.items():
        t = ENGINE / rel
        try:
            st = s.stat()
            if t.exists():
                tt = t.stat()
                if tt.st_size == st.st_size and int(tt.st_mtime) == int(st.st_mtime):
                    continue
            t.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(s, t)                                   # 只读源文件
            n_cp += 1
        except OSError as e:
            log("[engine] 复制失败 %s：%s" % (rel, e))
    for d, dirs, files in os.walk(ENGINE, topdown=True):
        rel_d = Path(d).relative_to(ENGINE)
        if rel_d == Path("."):
            dirs[:] = [x for x in dirs if x not in KEEP_TOP]
        dirs[:] = [x for x in dirs if x != "__pycache__"]
        for f in files:
            rel = rel_d / f
            if rel_d == Path(".") and f in KEEP_TOP:
                continue
            if rel not in want:
                try:
                    (ENGINE / rel).unlink()
                    n_rm += 1
                except OSError:
                    pass
    shutil.copy2(C.CONFIG, ENGINE / "config.json")             # 引擎读这份；lewei-vh/config.json 本身不改
    (ENGINE / ".lv_source").write_text("%s\n%s\n" % (src, time.strftime("%Y-%m-%d %H:%M:%S")), encoding="utf-8")
    log("[engine] 已从 %s 同步原系统代码（更新 %d 个文件，移除 %d 个）" % (src, n_cp, n_rm))
    return src, n_cp, n_rm


def info():
    try:
        s, t = (ENGINE / ".lv_source").read_text(encoding="utf-8").splitlines()[:2]
        return {"source": s, "synced_at": t}
    except Exception:  # noqa: BLE001
        return {"source": "", "synced_at": ""}


def load():
    """加载原系统 app 模块（不运行 main），返回模块对象。"""
    sys.dont_write_bytecode = True
    p = str(ENGINE)
    if p not in sys.path:
        sys.path.insert(0, p)
    import importlib
    E = importlib.import_module("app")
    return E
