"""lewei-vh 服务：原系统后端（engine，只读复制）+ 新界面外壳。

- 所有原系统页面 / 接口 / 权限 / 业务逻辑：原样由原系统 Handler 处理（同一个数据库，直接读写）。
- 新增：/ 与 /workbench 换成新外壳（导航重组 + 新主题 + 我的工作台 + 风险机遇中心）；
       /lv/* 静态资源；/api/lv/* 汇总接口（只读）。
- 不运行原系统的 6 个后台定时任务（自动重算快照、管控巡检、库存周任务、风险价格队列、企划自动排程、广告去重）。
"""
import json
import mimetypes
import os
import re
import sys
import traceback
import urllib.parse
from http.server import ThreadingHTTPServer

from . import auth, config as C, engine, rustcore, svc

WEB = C.ROOT / "web"
VER = "2.0"

# 新导航：按工作流 / 岗位重组。原系统里新增的菜单不在这里也会自动放进「其他」，不会丢。
GROUPS = [
    ("我的", ["home", "review", "mg"]),
    ("风险与机会", ["risk", "ro", "mro", "adreq", "casemgmt"]),
    ("经营与绩效", ["board", "dailyperf", "mplan", "annual-plan", "msum"]),
    ("作战台", ["ops", "planops"]),
    ("产品与定价", ["proddev", "pm", "pline", "plc", "shp"]),
    ("库存与采购", ["inv", "purchase"]),
    ("费用", ["fee"]),
    ("知识", ["aicases"]),
]
NEW = {"home": "我的工作台", "risk": "风险机遇中心"}
_NAV_RE = re.compile(r'(<nav id="tabs"[^>]*>)(.*?)(</nav>)', re.S)
_A_RE = re.compile(r'<a\s+href="#/([^"]+)"\s+data-k="([^"]+)"[^>]*>(.*?)</a>', re.S)


def _dump(o):
    return json.dumps(o, ensure_ascii=False, default=lambda v: sorted(v) if isinstance(v, set) else str(v)).encode("utf-8")


def build_shell(html):
    """把原系统 workbench.html 改造成新外壳；解析失败就只加主题和扩展脚本（功能不受影响）。"""
    m = _NAV_RE.search(html)
    if m:
        found = {}
        order = []
        for href, k, label in _A_RE.findall(m.group(2)):
            found[k] = (href, label.strip())
            order.append(k)
        for k, label in NEW.items():
            found.setdefault(k, (k, label))
        used, parts = set(), []
        for g, keys in GROUPS:
            links = []
            for k in keys:
                if k in found and k not in used:
                    used.add(k)
                    href, label = found[k]
                    links.append('<a href="#/%s" data-k="%s"%s>%s</a>' % (href, k, ' class="lv-new"' if k in NEW else "", label))
            if links:
                parts.append('<div class="side-g">%s</div>\n' % g + "\n".join(links))
        rest = [k for k in order if k not in used]
        if rest:
            parts.append('<div class="side-g">其他</div>\n' + "\n".join('<a href="#/%s" data-k="%s">%s</a>' % (found[k][0], k, found[k][1]) for k in rest))
        html = html[:m.start()] + m.group(1) + "\n" + "\n".join(parts) + "\n" + m.group(3) + html[m.end():]
    html = html.replace("</head>", '<link rel="stylesheet" href="/lv/lv-theme.css?v=%s">\n</head>' % VER, 1)
    html = re.sub(r'(<div class="brand">.*?</div>)', lambda mm: mm.group(1).replace("</div>", '<span class="lv-ver">新界面</span></div>', 1), html, count=1, flags=re.S)
    tag = '<script src="/lv/lv-ext.js?v=%s"></script>' % VER
    mm = re.search(r'<script src="/static/wb-core\.js[^"]*"></script>', html)
    html = html[:mm.end()] + "\n" + tag + html[mm.end():] if mm else html.replace("</body>", tag + "\n</body>")
    return html


def make_handler(E):
    Base = E.Handler

    class H(Base):
        server_version = "lewei-vh/" + VER

        def _lv_reset(self):
            for a in ("_raw_body", "_cp_cache", "_who_cache", "_scope_cache", "_gf_cache", "_vscope_cache"):
                setattr(self, a, None)

        def _lv_send(self, code, body, ctype):
            if hasattr(self, "_send"):
                return self._send(code, body, ctype)
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _lv_json(self, o, code=200):
            # 走原系统的 _json：运营 / 企划等无利润权限的角色，服务端同样去掉利润字段
            return Base._json(self, json.loads(_dump(o)), code)

        def _lv_static(self, p):
            fp = (WEB / p[len("/lv/"):]).resolve()
            if not str(fp).startswith(str(WEB.resolve())) or not fp.is_file():
                return self._lv_send(404, b"not found", "text/plain; charset=utf-8")
            ct = mimetypes.guess_type(str(fp))[0] or "application/octet-stream"
            if ct.startswith("text/") or "javascript" in ct:
                ct += "; charset=utf-8"
            return self._lv_send(200, fp.read_bytes(), ct)

        def _lv_shell(self):
            try:
                html = build_shell((E.WEB / "workbench.html").read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                traceback.print_exc()
                html = (E.WEB / "workbench.html").read_text(encoding="utf-8")
            return self._lv_send(200, html.encode("utf-8"), "text/html; charset=utf-8")

        def _lv_api(self, u):
            qs = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
            name = u.path[len("/api/lv/"):].strip("/")
            try:
                eu, _ = self._who()
                usr = auth.from_engine(eu)
                if not usr:
                    return self._lv_json({"error": "请先登录", "login": True}, 401)
                if name == "home":
                    return self._lv_json(dict(svc.home(usr), user=usr["name"]))
                if name == "risk":
                    return self._lv_json({"cases": svc.risk_cases(usr)})
                if name == "risk/detail":
                    return self._lv_json(svc.risk_detail(usr, qs.get("id")))
                if name == "system":
                    return self._lv_json(dict(svc.system(usr), engine=engine.info(), version=VER))
                if name == "refresh":
                    svc.clear_cache()
                    return self._lv_json({"ok": True})
                return self._lv_json({"error": "没有这个接口"}, 404)
            except Exception as e:  # noqa: BLE001
                traceback.print_exc()
                return self._lv_json({"error": "%s: %s" % (type(e).__name__, str(e).splitlines()[0][:300] if str(e) else "")}, 500)

        def do_GET(self):
            self._lv_reset()
            u = urllib.parse.urlparse(self.path)
            p = u.path.rstrip("/") or "/"
            if p.startswith("/lv/"):
                return self._lv_static(p)
            if p.startswith("/api/lv/"):
                return self._lv_api(u)
            if p in ("/", "/workbench", "/workbench.html"):
                try:
                    if self._need_login(p):
                        return None
                except Exception:  # noqa: BLE001
                    traceback.print_exc()
                return self._lv_shell()
            return Base.do_GET(self)

    return H


def main():
    sys.dont_write_bytecode = True
    C.ensure_config()
    engine.sync()
    port = int(os.environ.get("LV_PORT") or C.settings().get("port") or 8888)
    E = engine.load()
    E.PORT = port
    try:                                     # 人工操作触发的联动任务照常在本进程执行（与原系统 main() 相同的接线）
        from pulls import deps as _DP
        _DP.START_JOB[0] = E._start_job
    except Exception:  # noqa: BLE001
        pass
    srv = ThreadingHTTPServer(("0.0.0.0", port), make_handler(E))
    srv.daemon_threads = True
    (C.ROOT / "data").mkdir(exist_ok=True)
    (C.ROOT / "data" / "lewei.pid").write_text(str(os.getpid()))
    print("lewei-vh %s 已启动：http://127.0.0.1:%d   原系统接口 %s · Rust %s · 后台定时任务：不运行（由原系统负责）"
          % (VER, port, "已加载", "可用" if rustcore.status().get("rust") else "未编译，使用 Python 算法"), flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
