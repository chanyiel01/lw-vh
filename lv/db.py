"""数据库：psycopg2 连接池；查询返回 dict 列表；表 / 列存在性带缓存。全部只读，写操作只在 allow_write 时由调用方显式执行。"""
import os
import threading
import time

import psycopg2
from psycopg2 import extras  # noqa: F401

from . import config as C

_POOL = {"p": None}
_LOCK = threading.Lock()
_META = {}


def _dsn():
    cfg = C.config()
    dsn = cfg.get("dsn") or cfg.get("database") or ""
    if isinstance(dsn, dict):
        dsn = " ".join("%s=%s" % kv for kv in dsn.items())
    return os.environ.get("LV_DSN") or dsn


def connect():
    try:
        from psycopg2 import pool
    except Exception:  # noqa: BLE001
        pool = None
    if pool is None or not hasattr(getattr(pool, "ThreadedConnectionPool", None), "getconn"):
        return psycopg2.connect(_dsn())
    with _LOCK:
        if _POOL["p"] is None:
            _POOL["p"] = pool.ThreadedConnectionPool(1, 12, _dsn(), application_name="lewei-vh", connect_timeout=8)
    c = _POOL["p"].getconn()
    try:
        if c.closed:
            _POOL["p"].putconn(c, close=True)
            c = _POOL["p"].getconn()
        c.autocommit = True
    except Exception:  # noqa: BLE001
        pass
    return c


def release(c):
    try:
        if _POOL["p"] is not None:
            try:
                c.rollback()
            except Exception:  # noqa: BLE001
                pass
            _POOL["p"].putconn(c)
        else:
            c.close()
    except Exception:  # noqa: BLE001
        pass


def q(sql, args=None):
    c = connect()
    try:
        cur = c.cursor()
        cur.execute(sql, args or ())
        if cur.description is None:
            return []
        names = [d[0] for d in cur.description]
        return [dict(zip(names, r)) for r in cur.fetchall()]
    finally:
        release(c)


def one(sql, args=None):
    r = q(sql, args)
    return r[0] if r else None


def has(table):
    k = ("t", table)
    hit = _META.get(k)
    if hit and time.time() - hit[1] < 600:
        return hit[0]
    try:
        v = bool(one("SELECT to_regclass(%s) IS NOT NULL AS ok", ("public." + table,))["ok"])
    except Exception:  # noqa: BLE001
        v = False
    _META[k] = (v, time.time())
    return v


def cols(table):
    k = ("c", table)
    hit = _META.get(k)
    if hit and time.time() - hit[1] < 600:
        return hit[0]
    try:
        v = {r["column_name"] for r in q("SELECT column_name FROM information_schema.columns WHERE table_name=%s", (table,))}
    except Exception:  # noqa: BLE001
        v = set()
    _META[k] = (v, time.time())
    return v


def safe(sql, args=None, table=None):
    """表不存在或查询失败时返回 []，页面照常显示。"""
    if table and not has(table):
        return []
    try:
        return q(sql, args)
    except Exception as e:  # noqa: BLE001
        print("[db] %s :: %s" % (str(e).splitlines()[0][:200], sql[:120]), flush=True)
        return []
