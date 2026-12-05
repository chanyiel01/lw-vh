"""Rust 计算内核桥接：常驻子进程（rust/lewei_core），逐行协议；不可用时自动用等价的 Python 算法。"""
import math
import os
import subprocess
import threading

from . import config as C

_P = {"proc": None, "ok": None, "ver": ""}
_LOCK = threading.Lock()


def _exe():
    name = "lewei_core.exe" if os.name == "nt" else "lewei_core"
    for p in (C.ROOT / "bin" / name, C.ROOT / "rust" / "lewei_core" / "target" / "release" / name):
        if p.is_file():
            return str(p)
    return None


def _start():
    exe = _exe()
    if not exe or os.environ.get("LV_NO_RUST") == "1":
        _P["ok"] = False
        return
    try:
        flags = 0x08000000 if os.name == "nt" else 0          # CREATE_NO_WINDOW
        p = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             text=True, encoding="utf-8", bufsize=1, creationflags=flags)
        _P["proc"] = p
        r = _call_raw("PING", [])
        _P["ok"] = bool(r and r[0].startswith("PONG"))
        _P["ver"] = r[0].split("\t", 1)[1] if _P["ok"] else ""
    except Exception:  # noqa: BLE001
        _P["ok"] = False


def _clean(s):
    return str(s if s is not None else "").replace("\t", " ").replace("\n", " ").replace("\r", " ")


def _call_raw(cmd, lines):
    p = _P["proc"]
    p.stdin.write("%s\t%d\n" % (cmd, len(lines)))
    for l in lines:
        p.stdin.write(l + "\n")
    p.stdin.flush()
    out = []
    while True:
        l = p.stdout.readline()
        if not l:
            raise RuntimeError("rust core closed")
        l = l.rstrip("\n")
        if l == "END":
            return out
        out.append(l)


def _call(cmd, lines):
    with _LOCK:
        if _P["ok"] is None:
            _start()
        if not _P["ok"]:
            return None
        try:
            return _call_raw(cmd, lines)
        except Exception:  # noqa: BLE001
            _P["ok"] = None                # 下次重启进程
            try:
                _P["proc"].kill()
            except Exception:  # noqa: BLE001
                pass
            return None


def status():
    with _LOCK:
        if _P["ok"] is None:
            _start()
    return {"rust": bool(_P["ok"]), "version": _P["ver"] or "Python 回退算法", "exe": _exe() or ""}


# ---------------- 帖子SKU → 子SKU 最长子串匹配（广告归集到子SKU / 款式）
def match(kids, texts):
    kids = [str(k or "").upper().strip() for k in kids]
    if not texts:
        return []
    r = _call("MATCH", ["\t".join(_clean(k) for k in kids)] + [_clean(t) for t in texts])
    if r is not None and len(r) == len(texts):
        return [int(x) for x in r]
    order = sorted(range(len(kids)), key=lambda i: (-len(kids[i]), i))
    out = []
    for t in texts:
        u = str(t or "").upper()
        out.append(next((i for i in order if kids[i] and kids[i] in u), -1))
    return out


# ---------------- 分组求和
def agg(rows):
    """rows: [(key, [v1, v2, ...])] → {key: ([sum...], count)}（按首次出现顺序）"""
    if not rows:
        return {}
    r = _call("AGG", ["%s\t%s" % (_clean(k), "\t".join(repr(float(v or 0)) for v in vs)) for k, vs in rows])
    out = {}
    if r is not None:
        for l in r:
            f = l.split("\t")
            out[f[0]] = ([float(x) for x in f[1:-1]], int(f[-1]))
        return out
    for k, vs in rows:
        k = _clean(k)
        e = out.setdefault(k, [[0.0] * len(vs), 0])
        for i, v in enumerate(vs):
            e[0][i] += float(v or 0)
        e[1] += 1
    return {k: ([round(x, 6) for x in v[0]], v[1]) for k, v in out.items()}


# ---------------- 待办 / 风险综合排序
def rank(rows):
    """rows: [(id, 严重度权重, 次数, 已等小时, 影响金额)] → [(id, 分数)] 降序"""
    if not rows:
        return []
    r = _call("RANK", ["\t".join(_clean(x) for x in row) for row in rows])
    if r is not None:
        return [(l.split("\t")[0], float(l.split("\t")[1])) for l in r]
    out = []
    for i, sev, lvl, wait_h, imp in rows:
        lvl = max(float(lvl or 1), 1.0)
        wd = min(float(wait_h or 0) / 24.0, 9.0)
        s = float(sev or 0) * (1 + 0.25 * (lvl - 1)) * (1 + wd / 3) + math.log(1 + abs(float(imp or 0)))
        out.append((str(i), round(s, 3)))
    out.sort(key=lambda x: -x[1])
    return out
