"""用户：直接用原系统的登录会话（t_perm_session），lewei-vh 不再单独登录。
把原系统的用户补上兼任角色（extra_roles），得到岗位（运营/企划/店长/经理/广告）。"""
import json
import threading
import time

from . import db

ROLE_DUTY = {"operator": "op", "pm": "pm", "shop": "shop", "manager": "mgr", "ad": "ad"}
_C = {}
_L = threading.Lock()


def from_engine(u):
    """u：原系统 perm8888.current_user() 的结果 → lewei-vh 用户 dict（60 秒缓存）。"""
    if not u:
        return None
    uid = u.get("id")
    with _L:
        hit = _C.get(uid)
        if hit and time.time() - hit[1] < 60:
            return hit[0]
    extra = []
    try:
        r = db.one("SELECT extra_roles FROM t_perm_user WHERE id=%s", (uid,)) if "extra_roles" in db.cols("t_perm_user") else None
        extra = (r or {}).get("extra_roles") or []
        if isinstance(extra, str):
            extra = json.loads(extra or "[]")
    except Exception:  # noqa: BLE001
        extra = []
    codes = [u.get("role_code") or ""] + [x for x in extra if isinstance(x, str)]
    role = "admin" if "admin" in codes else ("manager" if "manager" in codes else (u.get("role_code") or "operator"))
    out = {"id": uid, "username": u.get("username"), "name": u.get("name") or u.get("username"), "role": role,
           "role_name": u.get("role_name") or "", "codes": codes,
           "duties": {ROLE_DUTY[c] for c in codes if c in ROLE_DUTY}, "all": role in ("admin", "manager")}
    with _L:
        _C[uid] = (out, time.time())
    return out
