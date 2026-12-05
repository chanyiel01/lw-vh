"""HTTP 服务：ThreadingHTTPServer；静态页 + JSON 接口；gzip；ETag。端口默认 8888（lewei.json 可改，不读 config.json 的 port）。"""
import gzip
import hashlib
import json
import mimetypes
import os
import sys
import traceback
import urllib.parse
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import auth, config as C, svc

WEB = C.ROOT / "web"


def _dump(o):
    return json.dumps(o, ensure_ascii=False, default=lambda v: sorted(v) if isinstance(v, set) else str(v)).encode("utf-8")


class H(BaseHTTPRequestHandler):
    server_version = "lewei-vh/1.0"

    def log_message(self, fmt, *a):
        if "/api/" in (a[0] if a else ""):
            sys.stdout.write("%s %s\n" % (self.log_date_time_string(), fmt % a))

    def _tok(self):
        c = SimpleCookie(self.headers.get("Cookie") or "")
        return c["lv_sid"].value if "lv_sid" in c else ""

    def _send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        etag = '"%s"' % hashlib.md5(body).hexdigest()
        if self.headers.get("If-None-Match") == etag and code == 200:
            self.send_response(304)
            self.end_headers()
            return
        gz = "gzip" in (self.headers.get("Accept-Encoding") or "") and len(body) > 1024
        if gz:
            body = gzip.compress(body, 5)
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("ETag", etag)
        self.send_header("Cache-Control", "no-cache")
        if gz:
            self.send_header("Content-Encoding", "gzip")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, o, code=200, extra=None):
        self._send(code, _dump(o), extra=extra)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if u.path.startswith("/api/"):
            return self._api(u, {})
        path = "index.html" if u.path in ("/", "") else u.path.lstrip("/")
        fp = (WEB / path).resolve()
        if not str(fp).startswith(str(WEB.resolve())) or not fp.is_file():
            fp = WEB / "index.html"
        ctype = mimetypes.guess_type(str(fp))[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype.endswith("javascript"):
            ctype += "; charset=utf-8"
        self._send(200, fp.read_bytes(), ctype)

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(n) or b"{}") if n else {}
        except Exception:  # noqa: BLE001
            body = {}
        return self._api(u, body)

    def _api(self, u, body):
        qs = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        name = u.path[5:]
        try:
            if name == "login":
                tok, usr = auth.login(body.get("username", ""), body.get("password", ""))
                if not tok:
                    return self._json({"error": usr}, 401)
                return self._json({"ok": True, "user": usr}, extra={"Set-Cookie": "lv_sid=%s; Path=/; HttpOnly; SameSite=Lax" % tok})
            usr = auth.user(self._tok())
            if not usr:
                return self._json({"error": "请先登录", "login": True}, 401)
            if name == "logout":
                auth.logout(self._tok())
                return self._json({"ok": True})
            R = {
                "me": lambda: {"user": usr},
                "home": lambda: svc.home(usr),
                "board": lambda: {**svc.board(usr, int(qs.get("days", 90))), "months": svc.board_months(usr, 3)},
                "risk": lambda: {"cases": svc.risk_cases(usr), "write": bool(C.settings().get("allow_write"))},
                "risk/detail": lambda: svc.risk_detail(usr, qs.get("id") or body.get("id")),
                "risk/act": lambda: svc.risk_act(usr, body.get("id"), body.get("action"), body.get("note", "")),
                "sku": lambda: svc.sku(usr, qs.get("site", ""), qs.get("parent", ""), int(qs.get("days", 90))),
                "pricing": lambda: svc.pricing(usr),
                "plan": lambda: svc.plan(usr, qs.get("month")),
                "system": lambda: svc.system(usr),
                "refresh": lambda: (svc.clear_cache(), {"ok": True})[1],
            }
            fn = R.get(name)
            if not fn:
                return self._json({"error": "没有这个接口"}, 404)
            return self._json(fn())
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            return self._json({"error": "%s: %s" % (type(e).__name__, str(e).splitlines()[0][:300] if str(e) else "")}, 500)


def main():
    C.ensure_config()
    port = int(os.environ.get("LV_PORT") or C.settings().get("port") or 8888)
    srv = ThreadingHTTPServer(("0.0.0.0", port), H)
    srv.daemon_threads = True
    (C.ROOT / "data").mkdir(exist_ok=True)
    (C.ROOT / "data" / "lewei.pid").write_text(str(os.getpid()))
    print("lewei-vh 已启动：http://127.0.0.1:%d   （Ctrl+C 停止）" % port, flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
