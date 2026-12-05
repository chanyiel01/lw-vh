"""业务接口。全部只读查询原数据库；风险机遇操作默认只记在本应用 data/lv_patches.json（演示模式），
lewei.json 里 allow_write=true 时才写回 t_ro_case（只改状态 / 留痕 / 处理人字段）。"""
import json
import threading
import time
from datetime import date, datetime, timedelta

from . import config as C
from . import db, rustcore, scope

SITE_CODE = {"美国": "US", "英国": "UK", "加拿大": "CA", "德国": "DE", "法国": "FR", "意大利": "IT", "西班牙": "ES",
             "日本": "JP", "墨西哥": "MX", "澳大利亚": "AU"}
KIND = {"clear_dispose": ("risk", "清仓弃置"), "aged_180": ("risk", "超库龄"), "slow": ("risk", "滞销"), "long": ("risk", "周转过长"),
        "fast": ("opp", "周转过快"), "margin_low": ("risk", "利润率偏低"), "margin_high": ("opp", "利润率偏高"),
        "fba_over": ("risk", "FBA 实际偏高"), "fba_under": ("risk", "FBA 理论偏高"), "fba_fee_err": ("risk", "FBA费用不准"),
        "manual": ("adj", "运营调价"), "price_dev": ("risk", "售价偏离企划价"), "color_gap": ("risk", "同款颜色价差大"),
        "tacos_cap": ("risk", "TACOS 超上限"), "return_high": ("risk", "退货率超标"),
        "kw_risk": ("risk", "投放风险"), "kw_opp": ("opp", "投放机遇"), "tok_risk": ("risk", "词元风险"), "tok_opp": ("opp", "词元机遇"),
        "mro_risk": ("risk", "企划风险信号"), "mro_opp": ("opp", "企划机遇信号")}
SEV_MAP = {"clear_dispose": "critical", "aged_180": "critical", "tacos_cap": "critical", "margin_low": "critical",
           "slow": "heavy", "long": "heavy", "return_high": "heavy", "fba_over": "heavy", "kw_risk": "heavy", "tok_risk": "heavy", "mro_risk": "heavy",
           "price_dev": "normal", "color_gap": "normal", "fba_under": "minor", "manual": "minor",
           "fast": "opp", "margin_high": "opp", "kw_opp": "opp", "tok_opp": "opp", "mro_opp": "opp"}
SEV_W = {"critical": 5, "heavy": 3, "normal": 2, "minor": 1, "opp": 2}
ST_CN = {"open": "待制定措施", "pending": "待店长审核", "approved": "待提交ERP价格队列", "queued": "待匹配价格队列", "matched": "待店长关闭",
         "closed": "已关闭", "rejected": "已驳回", "ignore_pending": "待店长确认忽略", "ignored": "已忽略", "executing": "执行中（不改价）",
         "adreq": "已转广告需求"}
# 状态 → 由谁处理
ST_DUTY = {"open": "op", "rejected": "op", "approved": "op", "queued": "op", "pending": "shop", "ignore_pending": "shop",
           "matched": "shop", "adreq": "ad", "executing": "", "closed": "", "ignored": ""}
ACTIONS = {  # key: (从哪些状态, 到哪个状态, 谁能做, 按钮名, 留痕文字)
    "submit": (("open", "rejected"), "pending", "op", "提交销售策略", "提交销售策略，等店长审核"),
    "resolved": (("open",), "matched", "op", "标记已处理", "运营标记已处理，待店长确认关闭"),
    "adreq": (("open",), "adreq", "op", "转广告需求", "转广告需求，交广告执行"),
    "ignore": (("open",), "ignore_pending", "op", "申请忽略", "申请忽略（与实际不符），等店长确认"),
    "approve": (("pending",), "approved", "shop", "审核通过", "审核通过，转运营在 ERP 提交价格队列"),
    "reject": (("pending",), "rejected", "shop", "驳回", "驳回"),
    "ignore_ok": (("ignore_pending",), "ignored", "shop", "同意忽略", "忽略（与实际不符），预警消除，5 天后重新检测"),
    "ignore_no": (("ignore_pending",), "open", "shop", "不同意忽略", "不同意忽略，继续处理"),
    "queued": (("approved",), "queued", "op", "已提交 ERP 价格队列", "已在 ERP 提交价格队列"),
    "skip_queue": (("approved",), "executing", "op", "跳过价格队列（不改价）", "跳过 ERP 价格队列（不改价 / 仅调促销或广告），直接进入执行"),
    "close": (("matched",), "closed", "shop", "关闭（5 天后重新检测）", "关闭（5 天后重新检测）"),
    "ad_done": (("adreq",), "executing", "ad", "广告已执行", "广告已执行，进入效果评估"),
}
PATCH_FILE = C.ROOT / "data" / "lv_patches.json"
_PL = threading.Lock()
_CACHE = {}
_CL = threading.Lock()


def J(v):
    """数据库值 → 可序列化；JSON 文本解析成对象"""
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, str) and v[:1] in "[{":
        try:
            return json.loads(v)
        except Exception:  # noqa: BLE001
            return v
    if hasattr(v, "is_finite"):        # Decimal
        return float(v)
    return v


def row(r):
    return {k: J(v) for k, v in r.items()}


def f(v):
    try:
        return float(v or 0)
    except Exception:  # noqa: BLE001
        return 0.0


def cached(key, fn, ttl=None):
    ttl = C.settings().get("cache_seconds", 60) if ttl is None else ttl
    with _CL:
        hit = _CACHE.get(key)
        if hit and time.time() - hit[0] < ttl:
            return hit[1]
    v = fn()
    with _CL:
        _CACHE[key] = (time.time(), v)
        if len(_CACHE) > 500:
            for k in sorted(_CACHE, key=lambda k: _CACHE[k][0])[:200]:
                _CACHE.pop(k, None)
    return v


def clear_cache():
    with _CL:
        _CACHE.clear()


def ukey(u):
    return "all" if u["all"] else u["username"]


# ------------------------------------------------------------------ 基础数据
def data_date():
    def go():
        r = db.safe("SELECT max(dt) AS d FROM t_profit_snap_parent", table="t_profit_snap_parent")
        d = r[0]["d"] if r and r[0]["d"] else date.today()
        return d if isinstance(d, date) else date.fromisoformat(str(d)[:10])
    return cached("data_date", go, 300)


def positions():
    def go():
        defs = {r["code"]: r for r in db.safe("SELECT code, name, lo, hi FROM t_pl_position_def", table="t_pl_position_def")}
        out = {}
        for r in db.safe("SELECT site, upper(parentsku) AS p, code FROM t_pl_position", table="t_pl_position"):
            d = defs.get(r["code"]) or {}
            out[(r["site"], r["p"])] = {"code": r["code"], "name": d.get("name") or r["code"], "lo": f(d.get("lo")) if d.get("lo") is not None else None,
                                        "hi": f(d.get("hi")) if d.get("hi") is not None else None}
        return out
    return cached("positions", go, 300)


def metrics(d0, d1):
    """(site, parent) → 销售额 / 利润（快照，不含广告）/ 回款 / 销量 / 广告费；广告后利润 = 利润 − 广告"""
    def go():
        out = {}
        for r in db.safe("""SELECT site, upper(parentsku) AS p, sum(post_sales) AS sales, sum(profit) AS profit, sum(collect) AS collect,
                                   sum(units) AS units FROM t_profit_snap_parent WHERE dt BETWEEN %s AND %s GROUP BY 1, 2""",
                         (d0, d1), table="t_profit_snap_parent"):
            out[(r["site"], r["p"])] = {"sales": f(r["sales"]), "profit": f(r["profit"]), "collect": f(r["collect"]), "units": f(r["units"]), "ad": 0.0}
        code_site = {v: k for k, v in SITE_CODE.items()}
        code_site["GB"] = "英国"
        for r in db.safe("""SELECT upper(countrycode) AS cc, upper(parentsku) AS p, sum(actualadcost) AS ad FROM t_ad_daily
                            WHERE reportdate BETWEEN %s AND %s GROUP BY 1, 2""", (str(d0), str(d1)), table="t_ad_daily"):
            k = (code_site.get(r["cc"], r["cc"]), r["p"])
            out.setdefault(k, {"sales": 0.0, "profit": 0.0, "collect": 0.0, "units": 0.0, "ad": 0.0})["ad"] += f(r["ad"])
        for v in out.values():
            s = v["sales"]
            v["margin_pre"] = v["profit"] / s if s else None
            v["margin"] = (v["profit"] - v["ad"]) / s if s else None
            v["tacos"] = v["ad"] / s if s else None
            v["collect_rate"] = v["collect"] / s if s else None
        return out
    return cached(("metrics", str(d0), str(d1)), go)


def inventory():
    def go():
        out = {}
        rs = db.safe("""SELECT site, upper(parentsku) AS p, sum(coalesce(fulfillable,0)) AS sell, sum(coalesce(shipped,0) + coalesce(receiving,0)) AS way,
                               sum(coalesce(finished,0)) AS home, sum(coalesce(units30,0)) AS u30
                        FROM t_inv_snap WHERE snap_date = (SELECT max(snap_date) FROM t_inv_snap) GROUP BY 1, 2""", table="t_inv_snap")
        for r in rs:
            u = f(r["u30"]) / 30.0
            out[(r["site"], r["p"])] = {"sell": f(r["sell"]), "way": f(r["way"]), "home": f(r["home"]), "u30": f(r["u30"]),
                                        "cover": round((f(r["sell"]) + f(r["way"])) / u) if u else None}
        return out
    return cached("inventory", go, 300)


def window(days):
    d1 = data_date()
    return d1 - timedelta(days=int(days) - 1), d1


# ------------------------------------------------------------------ 经营看板
def board(u, days=90):
    d0, d1 = window(days)
    M, P, I = metrics(d0, d1), positions(), inventory()
    rows = []
    for (site, p), m in M.items():
        if not m["sales"] or not scope.visible(u, site, p):
            continue
        pos = P.get((site, p)) or {}
        inv = I.get((site, p)) or {}
        mg = m["margin"]
        state = "无定位" if pos.get("lo") is None or mg is None else ("低于区间" if mg < pos["lo"] else "高于区间" if pos.get("hi") is not None and mg > pos["hi"] else "区间内")
        review = bool(pos.get("lo") is not None and mg is not None and mg < pos["lo"] and (inv.get("cover") or 0) > 120)
        rows.append({"site": site, "parent": p, **{k: round(v, 4) if isinstance(v, float) else v for k, v in m.items()},
                     "pos": pos.get("name") or "", "lo": pos.get("lo"), "hi": pos.get("hi"), "state": state, "review": review,
                     "cover": inv.get("cover"), "sell": inv.get("sell"), "home": inv.get("home")})
    rows.sort(key=lambda r: -r["sales"])
    tot = {k: sum(r[k] for r in rows) for k in ("sales", "profit", "ad", "collect", "units")}
    s = tot["sales"]
    tot.update(margin=(tot["profit"] - tot["ad"]) / s if s else None, tacos=tot["ad"] / s if s else None,
               collect_rate=tot["collect"] / s if s else None, below=sum(1 for r in rows if r["state"] == "低于区间"),
               review=sum(1 for r in rows if r["review"]))
    return {"from": str(d0), "to": str(d1), "rows": rows, "total": tot}


def board_months(u, months=3):
    d1 = data_date()
    d0 = (d1.replace(day=1) - timedelta(days=31 * (months - 1))).replace(day=1)
    out = {}
    for r in db.safe("""SELECT site, upper(parentsku) AS p, to_char(dt,'YYYY-MM') AS m, sum(post_sales) AS s, sum(profit) AS pr
                        FROM t_profit_snap_parent WHERE dt BETWEEN %s AND %s GROUP BY 1,2,3""", (d0, d1), table="t_profit_snap_parent"):
        if scope.visible(u, r["site"], r["p"]):
            out.setdefault((r["site"], r["p"]), {})[r["m"]] = {"sales": f(r["s"]), "profit": f(r["pr"]), "ad": 0.0}
    code_site = {v: k for k, v in SITE_CODE.items()}
    for r in db.safe("""SELECT upper(countrycode) AS cc, upper(parentsku) AS p, left(reportdate::text,7) AS m, sum(actualadcost) AS ad
                        FROM t_ad_daily WHERE reportdate BETWEEN %s AND %s GROUP BY 1,2,3""", (str(d0), str(d1)), table="t_ad_daily"):
        k = (code_site.get(r["cc"], r["cc"]), r["p"])
        if k in out and r["m"] in out[k]:
            out[k][r["m"]]["ad"] += f(r["ad"])
    res = []
    for (site, p), ms in out.items():
        for m, v in sorted(ms.items()):
            res.append({"site": site, "parent": p, "month": m, "sales": v["sales"], "ad": v["ad"],
                        "margin": (v["profit"] - v["ad"]) / v["sales"] if v["sales"] else None})
    return res


# ------------------------------------------------------------------ 风险机遇
def _patches():
    try:
        return json.loads(PATCH_FILE.read_text(encoding="utf-8")) if PATCH_FILE.exists() else {}
    except Exception:  # noqa: BLE001
        return {}


def _apply_patch(c, pt):
    p = pt.get(str(c["id"]))
    if not p:
        return c
    c = dict(c)
    for k, v in (p.get("fields") or {}).items():
        c[k] = v
    log = c.get("log") if isinstance(c.get("log"), list) else []
    c["log"] = log + (p.get("log") or [])
    c["_demo"] = True
    return c


def _obj(child):
    if not child:
        return "父SKU 整体"
    return ("款式 " + child[6:]) if str(child).startswith("STYLE:") else "子SKU " + child


def _brief(kind, m):
    pct = lambda v: "—" if v is None else "%.1f%%" % (f(v) * 100)  # noqa: E731
    if kind in ("fast", "long", "slow"):
        return "可售 %s 天 · 库存 %s · 日均 %s" % (m.get("cover", "—"), m.get("stock", "—"), m.get("daily7", "—"))
    if kind == "tacos_cap":
        return "TACOS %s · 广告前利润率 %s" % (pct(m.get("tacos")), pct(m.get("pre_ad")))
    if kind == "margin_low":
        return "近7天利润率 %s（%s %s–%s）" % (pct(m.get("margin7")), m.get("pos", ""), pct(m.get("lo")), pct(m.get("hi")))
    if kind == "price_dev":
        return "近7天均价 $%s vs 企划价 $%s（%s）" % (m.get("p7", "—"), m.get("plc", "—"), pct(m.get("dev")))
    if kind == "color_gap":
        return "颜色价差 %s" % pct(m.get("gap"))
    if kind == "return_high":
        return "退货率 %s vs 行业 %s" % (pct(m.get("rate")), pct(m.get("ind")))
    if kind in ("fba_over", "fba_under"):
        return "FBA 实际 / 理论差异（走费用问题单）"
    return ""


def _holder(site, p, st):
    d = ST_DUTY.get(st, "")
    if d == "op":
        return "运营 " + (scope.first(site, p, "运营", "第二运营") or "—")
    if d == "shop":
        return "店长 " + (scope.first(site, p, "店长", "运营组长") or "—")
    if d == "ad":
        return "广告 " + (scope.first(site, p, "广告") or "—")
    return "系统评估" if st == "executing" else "—"


def risk_cases(u, recent_days=14):
    def go():
        rs = db.safe("""SELECT * FROM t_ro_case WHERE status NOT IN ('closed','ignored')
                            OR coalesce(closed_at, updated_at, created_at) > now() - (%s || ' days')::interval
                        ORDER BY id DESC LIMIT 3000""", (str(recent_days),), table="t_ro_case")
        ids = [r["id"] for r in rs]
        iss = {}
        if ids:
            for r in db.safe("SELECT * FROM t_ro_issue WHERE case_id = ANY(%s) ORDER BY id", (ids,), table="t_ro_issue"):
                iss.setdefault(r["case_id"], []).append(row(r))
        return [dict(row(r), issues=iss.get(r["id"], [])) for r in rs]
    allc = cached(("ro_cases", recent_days), go, 30)
    pt = _patches()
    out = []
    now = datetime.now()
    for c in allc:
        if not scope.visible(u, c.get("site"), c.get("parentsku")):
            continue
        c = _apply_patch(c, pt)
        k = KIND.get(c.get("kind"), ("risk", c.get("kind")))
        sev = SEV_MAP.get(c.get("kind"), "normal")
        m = (c["issues"][0] if c["issues"] else {}).get("metrics") or {}
        try:
            age = (now - datetime.fromisoformat(str(c.get("updated_at") or c.get("created_at"))[:19])).total_seconds() / 3600
        except Exception:  # noqa: BLE001
            age = 0
        out.append({"id": c["id"], "site": c.get("site"), "parentsku": c.get("parentsku"), "child": c.get("child"), "kind": c.get("kind"),
                    "kind_name": k[1], "typ": k[0], "sev": sev, "level": c.get("level") or 1, "status": c.get("status"),
                    "status_cn": ST_CN.get(c.get("status"), c.get("status")), "obj": _obj(c.get("child")), "brief": _brief(c.get("kind"), m),
                    "hold": _holder(c.get("site"), c.get("parentsku"), c.get("status")), "created_at": c.get("created_at"),
                    "age_h": round(age, 1), "demo": bool(c.get("_demo"))})
    order = {i: s for i, s in rustcore.rank([(c["id"], SEV_W.get(c["sev"], 1), c["level"], c["age_h"], 0) for c in out])}
    for c in out:
        c["score"] = order.get(str(c["id"]), 0)
    out.sort(key=lambda c: -c["score"])
    return out


def risk_detail(u, cid):
    r = db.safe("SELECT * FROM t_ro_case WHERE id=%s", (int(cid),), table="t_ro_case")
    if not r:
        return {"error": "没有这条记录"}
    c = row(r[0])
    if not scope.visible(u, c.get("site"), c.get("parentsku")):
        return {"error": "不在你的负责范围"}
    c["issues"] = [row(x) for x in db.safe("SELECT * FROM t_ro_issue WHERE case_id=%s ORDER BY id", (int(cid),), table="t_ro_issue")]
    c = _apply_patch(c, _patches())
    site, p = c.get("site"), str(c.get("parentsku") or "").upper()
    k = KIND.get(c.get("kind"), ("risk", c.get("kind")))
    c.update(kind_name=k[1], typ=k[0], sev=SEV_MAP.get(c.get("kind"), "normal"), status_cn=ST_CN.get(c.get("status"), c.get("status")),
             obj=_obj(c.get("child")), hold=_holder(site, p, c.get("status")))
    # 关联
    d0, d1 = window(90)
    m = metrics(d0, d1).get((site, p)) or {}
    pos = positions().get((site, p)) or {}
    inv = inventory().get((site, p)) or {}
    cnt = lambda sql, args, t: (db.safe(sql, args, table=t) or [{"n": 0}])[0]["n"]  # noqa: E731
    rel = {
        "pos": pos.get("name"), "lo": pos.get("lo"), "hi": pos.get("hi"), "margin90": m.get("margin"), "tacos90": m.get("tacos"), "cover": inv.get("cover"),
        "ro_open": cnt("SELECT count(*) AS n FROM t_ro_case WHERE site=%s AND upper(parentsku)=%s AND status NOT IN ('closed','ignored')", (site, p), "t_ro_case"),
        "ro_total": cnt("SELECT count(*) AS n FROM t_ro_case WHERE site=%s AND upper(parentsku)=%s", (site, p), "t_ro_case"),
        "mg": [x["title"] for x in db.safe("SELECT title FROM t_mg_task WHERE site=%s AND upper(parentsku)=%s AND status='open' ORDER BY id DESC LIMIT 5", (site, p), table="t_mg_task")],
        "fee_open": cnt("SELECT count(*) AS n FROM t_fee_issue WHERE site=%s AND upper(parentsku)=%s AND status<>'resolved'", (site, p), "t_fee_issue"),
        "pack_open": cnt("SELECT count(*) AS n FROM t_pack_task WHERE upper(parentsku)=%s AND status='open'", (p,), "t_pack_task"),
        "lp_open": cnt("SELECT count(*) AS n FROM t_lp_alert WHERE site=%s AND upper(parentsku)=%s AND status='open'", (site, p), "t_lp_alert"),
        "adreq": cnt("SELECT count(*) AS n FROM t_wb_ad_request WHERE site=%s AND upper(parentsku)=%s", (site, p), "t_wb_ad_request"),
        "adreq_done": cnt("SELECT count(*) AS n FROM t_wb_ad_request WHERE site=%s AND upper(parentsku)=%s AND status='done'", (site, p), "t_wb_ad_request"),
        "plc": (db.safe("SELECT status FROM t_plc_plan WHERE site=%s AND upper(parentsku)=%s ORDER BY id DESC LIMIT 1", (site, p), table="t_plc_plan") or [{"status": ""}])[0]["status"],
        "people": (scope.pairs().get((site, p)) or {}).get("roles") or {},
    }
    duties = scope.duties(u, site, p)
    acts = [{"key": key, "name": a[3]} for key, a in ACTIONS.items() if c.get("status") in a[0] and (a[2] in duties or u["role"] == "admin")]
    if c.get("status") == "queued" and not C.settings().get("allow_write"):
        acts.append({"key": "matched", "name": "（演示）ERP 队列已匹配"})
    return {"case": c, "rel": rel, "actions": acts, "write": bool(C.settings().get("allow_write"))}


def risk_act(u, cid, key, note=""):
    det = risk_detail(u, cid)
    if det.get("error"):
        return det
    c = det["case"]
    if key == "matched" and c.get("status") == "queued":
        a = (("queued",), "matched", "op", "ERP 队列已匹配", "价格队列匹配成功，待店长关闭")
    else:
        a = ACTIONS.get(key)
        if not a or key not in {x["key"] for x in det["actions"]}:
            return {"error": "当前状态或你的岗位不能做这个操作"}
    to, who = a[1], u["name"]
    nowt = datetime.now().strftime("%Y-%m-%d %H:%M")
    entry = {"at": nowt, "by": who, "act": a[4], "note": note or ""}
    fields = {"status": to, "updated_at": datetime.now().isoformat(timespec="seconds")}
    if key == "submit":
        fields.update(submitted_by=who, submitted_at=fields["updated_at"])
    elif key in ("approve", "reject"):
        fields.update(reviewed_by=who, reviewed_at=fields["updated_at"], review_note=note or None)
    elif key == "ignore":
        fields.update(ignore_by=who, ignore_reason=note or "与实际不符", prev_status=c.get("status"))
    elif key in ("ignore_ok", "close", "resolved_close"):
        fields.update(closed_by=who, closed_at=fields["updated_at"], close_note=note or a[4])
    elif key == "ignore_no":
        fields["status"] = c.get("prev_status") or "open"
    elif key == "queued":
        fields.update(queued_by=who, queued_at=fields["updated_at"])
    if C.settings().get("allow_write"):
        cs = db.cols("t_ro_case")
        cur = db.one("SELECT log FROM t_ro_case WHERE id=%s", (int(cid),)) or {}
        log = J(cur.get("log")) if cur.get("log") else []
        log = (log if isinstance(log, list) else []) + [entry]
        sets, args = ["log=%s"], [json.dumps(log, ensure_ascii=False)]
        for k2, v in fields.items():
            if k2 in cs:
                sets.append("%s=%%s" % k2)
                args.append(v)
        db.q("UPDATE t_ro_case SET %s WHERE id=%%s" % ", ".join(sets), args + [int(cid)])
    else:
        with _PL:
            pt = _patches()
            p = pt.setdefault(str(cid), {"fields": {}, "log": []})
            p["fields"].update(fields)
            p["log"].append(entry)
            PATCH_FILE.parent.mkdir(exist_ok=True)
            PATCH_FILE.write_text(json.dumps(pt, ensure_ascii=False, indent=1), encoding="utf-8")
    clear_cache()
    return {"ok": True, "status": fields["status"], "status_cn": ST_CN.get(fields["status"]), "write": bool(C.settings().get("allow_write"))}


# ------------------------------------------------------------------ 工作台
def home(u):
    def go():
        items = []
        add = lambda **k: items.append(k)  # noqa: E731
        me = {u["name"], u["username"]}

        def mine(site, p, duty):
            if u["role"] == "admin":
                return True
            if duty == "mgr":
                return u["role"] == "manager" or "mgr" in scope.duties(u, site, p)
            return duty in scope.duties(u, site, p)

        for c in risk_cases(u):
            st = c["status"]
            d = ST_DUTY.get(st, "")
            if st in ("closed", "ignored", "executing") or not d:
                continue
            if mine(c["site"], c["parentsku"], d):
                add(tab="review" if d == "shop" else "todo", mod="风险机遇", title="#%s %s：%s" % (c["id"], c["kind_name"], c["parentsku"]),
                    sub="%s · %s · %s" % (c["obj"], c["brief"], c["status_cn"]), age=c["age_h"], sev=SEV_W.get(c["sev"], 1), level=c["level"],
                    link="#/risk/%s" % c["id"])
        for r in db.safe("SELECT id, site, parentsku, status, creator, created_at, note, mode FROM t_wb_ad_request WHERE status IN ('submitted','approved') ORDER BY id DESC LIMIT 300", table="t_wb_ad_request"):
            p = str(r["parentsku"] or "").upper()
            if not scope.visible(u, r["site"], p):
                continue
            if r["status"] == "submitted" and mine(r["site"], p, "shop"):
                add(tab="review", mod="广告需求", title="广告需求待审核：%s" % p, sub="运营 %s · %s" % (r["creator"] or "", (r["note"] or "")[:40]), age=_age(r["created_at"]), sev=2, level=1, link="#/sku/%s/%s" % (r["site"], p))
            if r["status"] == "approved" and mine(r["site"], p, "ad"):
                add(tab="todo", mod="广告需求", title="广告需求待执行：%s" % p, sub="店长已通过", age=_age(r["created_at"]), sev=2, level=1, link="#/sku/%s/%s" % (r["site"], p))
            if r["creator"] in me:
                add(tab="flow", mod="广告需求", title="我提交的广告需求：%s" % p, sub="当前：%s" % ("待店长审核" if r["status"] == "submitted" else "待广告执行"), age=_age(r["created_at"]), sev=1, level=1, link="#/sku/%s/%s" % (r["site"], p))
        for r in db.safe("SELECT id, site, parentsku, status, created_by, submitted_at, reviewed_by, review_note FROM t_plc_plan WHERE status IN ('pending','rejected') ORDER BY id DESC LIMIT 200", table="t_plc_plan"):
            p = str(r["parentsku"] or "").upper()
            if r["status"] == "pending" and (u["role"] in ("admin", "manager")):
                add(tab="review", mod="企划定价", title="企划定价待审核：%s %s" % (r["site"], p), sub="企划 %s 提交" % (r["created_by"] or ""), age=_age(r["submitted_at"]), sev=3, level=1, link="#/pricing")
            if r["status"] == "rejected" and r["created_by"] in me:
                add(tab="todo", mod="企划定价", title="方案被驳回：%s %s" % (r["site"], p), sub=r["review_note"] or "", age=_age(r["submitted_at"]), sev=3, level=1, link="#/pricing")
            if r["status"] == "pending" and r["created_by"] in me:
                add(tab="flow", mod="企划定价", title="我提交的方案：%s %s" % (r["site"], p), sub="等经理审核", age=_age(r["submitted_at"]), sev=1, level=1, link="#/pricing")
        for r in db.safe("SELECT id, site, parentsku, month, operator, status, margin FROM t_wb_sales_target WHERE status='pending_mgr' ORDER BY id DESC LIMIT 200", table="t_wb_sales_target"):
            if u["role"] in ("admin", "manager"):
                add(tab="review", mod="月度计划", title="%s 目标待审核：%s" % (r["month"], r["parentsku"]), sub="运营 %s · 目标利润率 %s" % (r["operator"] or "", "—" if r["margin"] is None else "%.1f%%" % (f(r["margin"]) * 100)), age=0, sev=3, level=1, link="#/plan")
        for r in db.safe("SELECT id, site, parentsku, month, operator, status FROM t_wb_sales_plan WHERE status IN ('submitted','draft','new','rejected') ORDER BY id DESC LIMIT 300", table="t_wb_sales_plan"):
            p = str(r["parentsku"] or "").upper()
            if r["status"] == "submitted" and mine(r["site"], p, "shop"):
                add(tab="review", mod="月度计划", title="%s 子SKU 计划待审核：%s" % (r["month"], p), sub="运营 %s" % (r["operator"] or ""), age=0, sev=2, level=1, link="#/plan")
            elif r["status"] in ("draft", "new", "rejected") and r["operator"] in me:
                add(tab="todo", mod="月度计划", title="%s 子SKU 计划未提交：%s" % (r["month"], p), sub="状态：%s" % r["status"], age=0, sev=2, level=1, link="#/plan")
        for r in db.safe("SELECT site, upper(parentsku) AS p, count(*) AS n, min(created_at) AS t FROM t_lp_alert WHERE status='open' GROUP BY 1,2", table="t_lp_alert"):
            if scope.visible(u, r["site"], r["p"]) and mine(r["site"], r["p"], "op"):
                add(tab="todo", mod="价格变动", title="价格变动 %s 条待核对：%s" % (r["n"], r["p"]), sub="到亚马逊核对后提交页面价", age=_age(r["t"]), sev=2, level=1, link="#/sku/%s/%s" % (r["site"], r["p"]))
        FEE = {"op": ("op", "待运营校对"), "case": ("op", "待运营开 CASE"), "plan": ("pm", "待企划确认"), "fix": ("pm", "待 ERP 修改 · 企划督促"),
               "shop_case": ("shop", "待店长确认开 CASE"), "shop": ("shop", "待店长关闭")}
        for r in db.safe("SELECT id, site, parentsku, child_sku, status, impact30, status_at FROM t_fee_issue WHERE status IN ('op','case','plan','fix','shop_case','shop')", table="t_fee_issue"):
            p = str(r["parentsku"] or "").upper()
            d, cn = FEE[r["status"]]
            if scope.visible(u, r["site"], p) and mine(r["site"], p, d):
                add(tab="review" if d == "shop" else "todo", mod="费用问题单", title="%s：%s" % (cn, r["child_sku"] or p), sub="30 天影响 $%.0f" % f(r["impact30"]), age=_age(r["status_at"]), sev=2, level=1, link="#/sku/%s/%s" % (r["site"], p))
        PK = {"pending": "pm", "shop_dispatch": "shop", "op_case": "op"}
        for r in db.safe("SELECT upper(parentsku) AS p, stage, count(*) AS n, min(opened_at) AS t FROM t_pack_task WHERE status='open' GROUP BY 1,2", table="t_pack_task"):
            d = PK.get(r["stage"], "pm")
            hit = [k for k in scope.pairs() if k[1] == r["p"] and scope.visible(u, *k) and mine(k[0], k[1], d)]
            if hit:
                add(tab="todo" if d != "shop" else "review", mod="包装", title="包装任务 %s 个：%s" % (r["n"], r["p"]), sub="阶段：%s" % r["stage"], age=_age(r["t"]), sev=1, level=1, link="#/sku/%s/%s" % (hit[0][0], r["p"]))
        for r in db.safe("SELECT id, keyword, title, status, assignee, created_by FROM t_mro_signal WHERE status IN ('pending_mgr','in_progress','open') ORDER BY id DESC LIMIT 100", table="t_mro_signal"):
            if r["status"] == "pending_mgr" and u["role"] in ("admin", "manager"):
                add(tab="review", mod="市场信号", title="市场信号待审核：%s" % (r["keyword"] or ""), sub=r["title"] or "", age=0, sev=2, level=1, link="#/risk")
            elif r["status"] != "pending_mgr" and any(n in str(r["assignee"] or "") for n in me):
                add(tab="todo", mod="市场信号", title="市场信号待落实：%s" % (r["keyword"] or ""), sub=r["title"] or "", age=0, sev=2, level=1, link="#/risk")
        rk = {str(i): s for i, s in rustcore.rank([(i, it["sev"], it["level"], it["age"], 0) for i, it in enumerate(items)])}
        for i, it in enumerate(items):
            it["score"] = rk.get(str(i), 0)
            it["late"] = it["age"] > 72
        items.sort(key=lambda x: -x["score"])
        b = board(u, 30)
        auto = {
            "ro_auto": (db.safe("SELECT count(*) AS n FROM t_ro_case WHERE closed_by='系统' AND closed_at > now() - interval '30 days'", table="t_ro_case") or [{"n": 0}])[0]["n"],
            "pack_auto": (db.safe("SELECT count(*) AS n FROM t_pack_task WHERE status IN ('done','void') AND closed_note LIKE '系统%%' AND closed_at > now() - interval '30 days'", table="t_pack_task") or [{"n": 0}])[0]["n"],
        }
        return {"items": items[:300], "total": b["total"], "rows": len(b["rows"]), "auto": auto, "from": b["from"], "to": b["to"]}
    return cached(("home", ukey(u), u["role"]), go, 30)


def _age(t):
    if not t:
        return 0
    try:
        return round((datetime.now() - datetime.fromisoformat(str(t)[:19].replace(" ", "T"))).total_seconds() / 3600, 1)
    except Exception:  # noqa: BLE001
        return 0


# ------------------------------------------------------------------ 单品全貌
def sku(u, site, p, days=90):
    p = str(p or "").upper()
    if not scope.visible(u, site, p):
        return {"error": "不在你的负责范围"}
    d0, d1 = window(days)
    m = metrics(d0, d1).get((site, p)) or {}
    pos = positions().get((site, p)) or {}
    inv = inventory().get((site, p)) or {}
    kids = db.safe("""SELECT upper(chidsku) AS c, sum(post_sales) AS s, sum(units) AS n FROM t_profit_snap_child
                      WHERE site=%s AND upper(parentsku)=%s AND dt BETWEEN %s AND %s GROUP BY 1""", (site, p, d0, d1), table="t_profit_snap_child")
    smap = {}
    for r in db.safe("""SELECT upper(child_sku) AS c, style, count(*) AS n FROM t_sku_style_def WHERE site=%s AND NOT coalesce(deleted,false)
                        AND (upper(parent_sku)=%s OR (parent_sku IS NULL AND upper(child_sku) LIKE %s)) GROUP BY 1,2 ORDER BY 3 DESC""",
                     (site, p, p + "%"), table="t_sku_style_def"):
        smap.setdefault(r["c"], r["style"])
    kid_list = sorted({r["c"] for r in kids} | set(smap))
    ads = db.safe("""SELECT sellersku, sum(actualadcost) AS ad FROM t_ad_daily WHERE upper(countrycode)=%s AND upper(parentsku)=%s
                     AND reportdate BETWEEN %s AND %s GROUP BY 1""", (SITE_CODE.get(site, site), p, str(d0), str(d1)), table="t_ad_daily")
    hit = rustcore.match(kid_list, [a["sellersku"] for a in ads])
    rows = [("S|" + (smap.get(r["c"]) or r["c"]), [f(r["s"]), f(r["n"]), 0.0]) for r in kids]
    unmatched = 0.0
    for a, i in zip(ads, hit):
        if i >= 0:
            rows.append(("S|" + (smap.get(kid_list[i]) or kid_list[i]), [0.0, 0.0, f(a["ad"])]))
        else:
            unmatched += f(a["ad"])
    g = rustcore.agg(rows)
    ts = sum(v[0][0] for v in g.values()) or 1
    ta = sum(v[0][2] for v in g.values()) or 1
    styles = sorted(({"style": k[2:], "sales": v[0][0], "units": v[0][1], "ad": v[0][2], "s_share": v[0][0] / ts, "a_share": v[0][2] / ta} for k, v in g.items()),
                    key=lambda x: -x["sales"])
    lead = max(styles, key=lambda x: x["ad"])["style"] if styles and max(x["ad"] for x in styles) > 0 else None
    for s_ in styles:
        s_["lead"] = s_["style"] == lead
        s_["organic"] = (not s_["lead"]) and s_["s_share"] >= 0.12 and s_["a_share"] <= 0.03
    returns = db.safe("""SELECT reason, sum(quantity) AS n FROM t_fba_return_detail WHERE upper(parent_sku)=%s AND site=%s AND return_date >= %s
                         GROUP BY 1 ORDER BY 2 DESC LIMIT 8""", (p, site, str(d0)), table="t_fba_return_detail")
    risks = [c for c in risk_cases(u) if c["site"] == site and str(c["parentsku"]).upper() == p and c["status"] not in ("closed", "ignored")]
    plans = [row(r) for r in db.safe("""SELECT id, status, created_by, created_at, submitted_at, reviewed_by, reviewed_at, review_note FROM t_plc_plan
                                         WHERE site=%s AND upper(parentsku)=%s ORDER BY id DESC LIMIT 5""", (site, p), table="t_plc_plan")]
    months = [x for x in board_months(u, 3) if x["site"] == site and x["parent"] == p]
    return {"site": site, "parent": p, "from": str(d0), "to": str(d1), "m": m, "pos": pos, "inv": inv, "styles": styles, "lead": lead,
            "unmatched_ad": unmatched, "returns": [row(r) for r in returns], "risks": risks, "plans": plans, "months": months,
            "people": (scope.pairs().get((site, p)) or {}).get("roles") or {}, "rust": rustcore.status()["rust"]}


# ------------------------------------------------------------------ 定价
def pricing(u):
    b = board(u, 90)
    latest = {}
    for r in db.safe("SELECT DISTINCT ON (site, upper(parentsku)) site, upper(parentsku) AS p, id, status, created_by, submitted_at, reviewed_by, reviewed_at FROM t_plc_plan ORDER BY site, upper(parentsku), id DESC", table="t_plc_plan"):
        latest[(r["site"], r["p"])] = row(r)
    pack = {r["p"]: r["n"] for r in db.safe("SELECT upper(parentsku) AS p, count(*) AS n FROM t_pack_task WHERE status='open' GROUP BY 1", table="t_pack_task")}
    out = []
    for x in b["rows"]:
        pl = latest.get((x["site"], x["parent"]))
        st = pl["status"] if pl else ""
        stage = "dev" if x["review"] else ("rev" if st == "pending" else "live" if st in ("approved", "adopted") else ("pack" if pack.get(x["parent"]) and not pl else "plan"))
        out.append({**x, "plan": pl, "pack_open": pack.get(x["parent"], 0), "stage": stage})
    return {"rows": out, "from": b["from"], "to": b["to"]}


# ------------------------------------------------------------------ 计划
def plan(u, month=None):
    month = month or data_date().strftime("%Y-%m")
    b = {(r["site"], r["parent"]): r for r in board(u, 90)["rows"]}
    sp = {(r["site"], str(r["parentsku"]).upper()): r for r in db.safe("SELECT site, parentsku, status, operator, submitted_at, reviewer FROM t_wb_sales_plan WHERE month=%s", (month,), table="t_wb_sales_plan")}
    out = []
    for r in db.safe("SELECT * FROM t_wb_sales_target WHERE month=%s ORDER BY sales DESC NULLS LAST", (month,), table="t_wb_sales_target"):
        k = (r["site"], str(r["parentsku"]).upper())
        if not scope.visible(u, *k):
            continue
        h = b.get(k) or {}
        s = sp.get(k) or {}
        out.append({"site": k[0], "parent": k[1], "operator": r.get("operator"), "units": f(r.get("units")), "sales": f(r.get("sales")),
                    "margin": J(r.get("margin")), "tacos": J(r.get("tacos")), "status": r.get("status"), "review_note": r.get("review_note"),
                    "hist": h.get("margin"), "pos": h.get("pos"), "lo": h.get("lo"), "hi": h.get("hi"), "cover": h.get("cover"),
                    "plan_status": s.get("status") or "未制定"})
    return {"month": month, "rows": out}


# ------------------------------------------------------------------ 系统
def system(u):
    s = C.settings()
    try:
        ok = db.one("SELECT 1 AS ok")["ok"] == 1
    except Exception as e:  # noqa: BLE001
        ok = str(e)
    _, src = C.ensure_config()
    return {"db": ok, "data_date": str(data_date()), "rust": rustcore.status(), "allow_write": bool(s.get("allow_write")), "port": s.get("port"),
            "config": src, "pairs": len(scope.pairs()), "user": {k: (sorted(v) if isinstance(v, set) else v) for k, v in u.items()},
            "demo_patches": len(_patches())}
