"""负责范围：与原系统 core/datascope.py 相同的规则，但本应用自己用 SQL 只读查询，不导入原代码。
ERP Listing 授权（t_listing_auth 最新一条）→ 叠加广告负责人（t_ad_person_auth）→ 叠加手动调整（t_perm_pair_override，优先）。"""
import re
import threading
import time

from . import db

PERSON_COLS = ("operationchargername", "operationchargertwoname", "planningdirectorname", "operategroupleadername",
               "shopmanagername", "brandmanagername", "productmanagername")
ROLE_CN = {"operationchargername": "运营", "operationchargertwoname": "第二运营", "planningdirectorname": "企划",
           "operategroupleadername": "运营组长", "shopmanagername": "店长", "brandmanagername": "品牌经理",
           "productmanagername": "产品经理"}
ROLE_LIST = ["运营", "第二运营", "企划", "运营组长", "店长", "品牌经理", "产品经理", "广告"]
TIME_COLS = ("lastmodificationtime", "lastmodifytime", "lastupdatetime", "updatetime", "modifytime",
             "lastoperatetime", "operatetime", "creationtime", "createtime", "fetched_at")
# 角色 → 本应用的「岗位」
DUTY = {"运营": "op", "第二运营": "op", "企划": "pm", "运营组长": "shop", "店长": "shop", "品牌经理": "mgr", "产品经理": "mgr", "广告": "ad"}
_C = {"t": 0, "d": None}
_L = threading.Lock()


def split_names(v):
    return [x.strip() for x in re.split(r"[、,，/]+", str(v or "")) if x.strip()]


def _load():
    pairs = {}
    if db.has("t_listing_auth"):
        cs = db.cols("t_listing_auth")
        pc = [c for c in PERSON_COLS if c in cs]
        tc = [c for c in TIME_COLS if c in cs]
        order = ("coalesce(%s) DESC NULLS LAST" % ", ".join("nullif(left(replace(%s::text,'T',' '),19),'')" % c for c in tc)) if tc else "1"
        sku = "sku" if "sku" in cs else "NULL"
        rows = db.safe("SELECT countryname AS site, upper(parentsku) AS p, %s AS skus%s FROM t_listing_auth WHERE coalesce(parentsku,'')<>'' ORDER BY %s"
                       % (sku, "".join(", " + c for c in pc), order))
        for r in rows:
            if not r["site"] or not r["p"]:
                continue
            k = (r["site"], r["p"])
            g = pairs.get(k)
            if g is None:
                g = pairs[k] = {"roles": {ROLE_CN[c]: (r.get(c) or "").strip() for c in pc}, "children": set()}
            for s in str(r.get("skus") or "").split(","):
                if s.strip():
                    g["children"].add(s.strip().upper())
    for r in db.safe("SELECT site, upper(parentsku) AS p, ad_person FROM t_ad_person_auth WHERE coalesce(ad_person,'')<>''", table="t_ad_person_auth"):
        g = pairs.setdefault((r["site"], r["p"]), {"roles": {}, "children": set()})
        g["roles"]["广告"] = str(r["ad_person"]).strip()
    for r in db.safe("SELECT site, upper(parentsku) AS p, roles FROM t_perm_pair_override", table="t_perm_pair_override"):
        rm = r["roles"] if isinstance(r["roles"], dict) else {}
        g = pairs.setdefault((r["site"], r["p"]), {"roles": {}, "children": set()})
        for rl in ROLE_LIST:
            if rl in rm and rm[rl] is not None:
                g["roles"][rl] = str(rm[rl]).strip()
    for g in pairs.values():
        ppl = {}
        for rl in ROLE_LIST:
            for nm in split_names(g["roles"].get(rl)):
                ppl.setdefault(nm, [])
                if rl not in ppl[nm]:
                    ppl[nm].append(rl)
        g["people"] = ppl
    return pairs


def pairs():
    with _L:
        if _C["d"] is not None and time.time() - _C["t"] < 300:
            return _C["d"]
    d = _load()
    with _L:
        _C.update(t=time.time(), d=d)
    return d


def who(site, parent, role):
    g = pairs().get((site, str(parent or "").upper())) or {}
    return split_names((g.get("roles") or {}).get(role))


def first(site, parent, *roles):
    for rl in roles:
        n = who(site, parent, rl)
        if n:
            return n[0]
    return ""


def mine(user):
    """→ {(site, parent): set(岗位)}；管理员 / 经理 → None（全部可见）"""
    if user["all"]:
        return None
    out = {}
    names = {user["name"], user["username"]}
    for k, g in pairs().items():
        duties = {DUTY[rl] for nm in names for rl in g["people"].get(nm, []) if rl in DUTY}
        if duties:
            out[k] = duties
    return out


def visible(user, site, parent):
    m = mine(user)
    return m is None or (site, str(parent or "").upper()) in m


def duties(user, site, parent):
    """这个人在这个父SKU 上的岗位集合（管理员 / 经理视为全部）"""
    if user["all"]:
        return {"op", "pm", "shop", "mgr", "ad"} if user["role"] == "admin" else {"mgr"} | user["duties"]
    return (mine(user) or {}).get((site, str(parent or "").upper()), set())
