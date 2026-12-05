"""登录：读原系统 t_perm_user（同一套账号密码，PBKDF2 校验与原系统一致），只读；会话存在本进程内存。"""
import hashlib
import hmac
import json
import secrets
import threading
import time

from . import db

_S = {}
_L = threading.Lock()
TTL = 12 * 3600
ROLE_DUTY = {"operator": "op", "pm": "pm", "shop": "shop", "manager": "mgr", "ad": "ad"}


def _check(pw, stored):
    try:
        salt, h = str(stored).split("$", 1)
    except Exception:  # noqa: BLE001
        return False
    calc = hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), salt.encode("utf-8"), 100_000).hex()
    return hmac.compare_digest(calc, h)


def login(username, pw):
    if not db.has("t_perm_user"):
        return None, "数据库里没有 t_perm_user（原系统的用户表）"
    r = db.one("""SELECT u.id, u.username, coalesce(nullif(u.name,''), u.username) AS name, u.password_hash, u.is_active,
                         coalesce(r.code,'') AS role, u.extra_roles
                  FROM t_perm_user u LEFT JOIN t_perm_role r ON r.id = u.role_id WHERE u.username=%s""", (username.strip(),))
    if not r or not r["is_active"] or not _check(pw, r["password_hash"] or ""):
        return None, "用户名或密码不对"
    extra = r["extra_roles"]
    if isinstance(extra, str):
        try:
            extra = json.loads(extra)
        except Exception:  # noqa: BLE001
            extra = []
    extra = [x for x in (extra or []) if isinstance(x, str)]
    codes = [r["role"]] + extra
    duties = {ROLE_DUTY[c] for c in codes if c in ROLE_DUTY}
    role = "admin" if "admin" in codes else ("manager" if "manager" in codes else (r["role"] or "operator"))
    u = {"id": r["id"], "username": r["username"], "name": r["name"], "role": role, "codes": codes, "duties": duties,
         "all": role in ("admin", "manager")}
    tok = secrets.token_urlsafe(24)
    with _L:
        _S[tok] = (u, time.time())
    return tok, u


def user(tok):
    with _L:
        hit = _S.get(tok or "")
        if not hit:
            return None
        if time.time() - hit[1] > TTL:
            _S.pop(tok, None)
            return None
        _S[tok] = (hit[0], time.time())
        return hit[0]


def logout(tok):
    with _L:
        _S.pop(tok or "", None)
