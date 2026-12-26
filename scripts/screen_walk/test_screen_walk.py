"""画面の確かめの共通の道具（screen_walk.py）の試験（#445）。

ブラウザは偽物（Playwright を使わない）、門番は手元の口の偽物（127.0.0.1 の空いた番号）で照らす。
合言葉の値が、道具の出力（標準出力・標準エラー）・記録（walk.json）・置き場のどのファイルにも出ないことを照らす。
"""
from __future__ import annotations

import contextlib
import errno
import io
import json
import os
import pickle
import signal
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from urllib.parse import urlsplit

import screen_walk as sw

USER = "agent-user-q7Zx"
PASSWORD = "pw-Secret-9fK2mR"
RUN = "20261211T000000Z-1"
#: 記録から鍵を外す印（Case.write_record の change に渡す）
DROP = object()

#: 組の印を持つ処理（役 → PID）と、印を持たない処理。道具が記録の PID と組の印を照らすので、本物の処理を起こす
MARKED: "dict[str, int]" = {}
_PROCS: list = []


def _sleeper(env):
    p = subprocess.Popen([sys.executable, "-I", "-c", "import sys; sys.stdin.read()"], stdin=subprocess.PIPE, env=env)
    _PROCS.append(p)
    return p.pid


def setUpModule():
    base = {"PATH": os.environ.get("PATH", "")}
    for role in ("ui", "gdm"):
        MARKED[role] = _sleeper({**base, sw.RUN_MARK: RUN})
    MARKED["plain"] = _sleeper(base)


def tearDownModule():
    sys.meta_path[:] = [f for f in sys.meta_path if not isinstance(f, sw.CaseImports)]   # 試験の流れの後に残さない
    for p in _PROCS:
        p.stdin.close()
        try:
            p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()


# ------------------------------------------------------------------ 偽の門番

class _Auth(BaseHTTPRequestHandler):
    def log_message(self, *a):   # noqa: D401 - 試験の出力を汚さない
        pass

    def _token(self):
        for part in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == sw.SESSION_COOKIE:
                return v
        return None

    def _json(self, obj, status=200):
        body = json.dumps(obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        s = self.server
        if self.path == "/auth/state":
            if s.odd_state:
                self._json(["not", "a", "dict"])
                return
            tok = self._token()
            user = {"name": "x", "role": s.role, "must_change_password": s.must_change} if tok in s.sessions else None
            self._json({"license": {"usable": s.usable}, "needs_setup": False, "user": user})
        else:
            self._json({}, 404)

    def do_POST(self):
        s = self.server
        if self.path == "/auth/logout":
            tok = self._token()
            if not s.keep_session:
                s.sessions.discard(tok)
            s.logouts += 1
            self._json({"ok": True})
        else:
            self._json({}, 404)


class Gatekeeper:
    def __init__(self):
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), _Auth)
        self.srv.sessions = set()
        self.srv.role = sw.ROLE_ADMIN
        self.srv.must_change = False
        self.srv.usable = True
        self.srv.keep_session = False
        self.srv.logouts = 0
        self.srv.odd_state = False
        self.srv.login_posts = 0
        self.port = self.srv.server_address[1]
        self.origin = f"http://127.0.0.1:{self.port}"
        self.t = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.t.start()

    def try_login(self, user, password):
        self.srv.login_posts += 1
        if user == USER and password == PASSWORD:
            tok = f"tok-{len(self.srv.sessions) + 1}-{os.getpid()}"
            self.srv.sessions.add(tok)
            return tok
        return None

    def stop(self):
        self.srv.shutdown()
        self.srv.server_close()


class _Redirect(BaseHTTPRequestHandler):
    """どの要求にも、決めた番号の転送（Location は server.to + 道）を返す。"""

    def log_message(self, *a):   # noqa: D401
        pass

    def _go(self):
        self.send_response(self.server.code)
        self.send_header("Location", self.server.to + self.path)
        self.send_header("Content-Length", "0")
        self.end_headers()

    do_GET = do_POST = _go


class _Seen(BaseHTTPRequestHandler):
    """来た要求の道と Cookie の見出しを控える（転送の先）。"""

    def log_message(self, *a):   # noqa: D401
        pass

    def _seen(self):
        self.server.seen.append((self.command, self.path, self.headers.get("Cookie")))
        body = b'{"user": null}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_POST = _seen


@contextmanager
def redirecting(code):
    """転送を返す偽の組の口と、転送の先（控える口）を起こす。(転送する口の origin, 控えの list) を渡す。"""
    seen = ThreadingHTTPServer(("127.0.0.1", 0), _Seen)
    seen.seen = []
    red = ThreadingHTTPServer(("127.0.0.1", 0), _Redirect)
    red.code, red.to = code, f"http://127.0.0.1:{seen.server_address[1]}"
    ts = [threading.Thread(target=x.serve_forever, daemon=True) for x in (seen, red)]
    for t in ts:
        t.start()
    try:
        yield f"http://127.0.0.1:{red.server_address[1]}", seen.seen
    finally:
        for x in (red, seen):
            x.shutdown()
            x.server_close()


def unused_port():
    """試験が持つ、待ち受けない口（繋ぐと断られる。持つ間は、ほかの処理がこの口で待ち受けられない）。(socket, 番号)。"""
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    return s, s.getsockname()[1]


def proxy_auth(proxy) -> str:
    """手元の門の資格の見出しの値（Playwright が proxy の設定から作る物と同じ形）。"""
    import base64
    return "Basic " + base64.b64encode(f"{proxy.user}:{proxy.password}".encode()).decode()


def via_proxy(port, method, url, *, auth, headers=None, body=None, timeout=10):
    """手元の門（port）へ、proxy の形（絶対の URL）で 1 つ送る。(状態の番号, 見出し, 本文) を返す。"""
    import http.client
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        h = dict(headers or {})
        if auth is not None:
            h["Proxy-Authorization"] = auth
        c.request(method, url, body=body, headers=h)
        r = c.getresponse()
        return r.status, r.headers, r.read()
    finally:
        c.close()


class _Upstream(BaseHTTPRequestHandler):
    """手元の門の試験の組の口: 来た要求（method・道・見出し・本文）を控え、道で決めた返りを返す。"""

    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True

    def log_message(self, *a):   # noqa: D401
        pass

    def _body(self):
        if (self.headers.get("Transfer-Encoding") or "").lower() == "chunked":
            out = b""
            while True:
                size = int(self.rfile.readline().split(b";")[0], 16)
                if size == 0:
                    self.rfile.readline()
                    return out
                out += self.rfile.read(size)
                self.rfile.readline()
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""

    def _go(self):
        srv = self.server
        body = self._body()
        srv.seen.append({"method": self.command, "path": self.path, "headers": dict(self.headers.items()),
                         "raw_headers": list(self.headers.items()), "body": body})
        path = urlsplit(self.path).path
        if path == "/redirect":
            self.send_response_only(302)
            self.send_header("Location", srv.to + "/leak?k=q-Secret-1")
            self.send_header("Content-Length", "0")
            self.end_headers()
        elif path in ("/stream-chunked", "/stream-length", "/stream-close"):
            first, second = b"first-piece", b"second-piece"
            self.send_response_only(200)
            if path == "/stream-chunked":
                self.send_header("Transfer-Encoding", "chunked")
            elif path == "/stream-length":
                self.send_header("Content-Length", str(len(first + second)))
            else:
                self.send_header("Connection", "close")
                self.close_connection = True
            self.end_headers()
            for i, piece in enumerate((first, second)):
                if i:
                    srv.go_on.wait(10)
                self.wfile.write(b"%x\r\n%s\r\n" % (len(piece), piece) if path == "/stream-chunked" else piece)
                self.wfile.flush()
            if path == "/stream-chunked":
                self.wfile.write(b"0\r\n\r\n")
        elif path == "/empty":
            self.send_response_only(204)
            self.end_headers()
        else:
            data = b"hello:" + body
            self.send_response_only(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Set-Cookie", "a=1; Path=/")
            self.send_header("Set-Cookie", "b=2; Path=/")
            self.send_header("Connection", "X-Up-Hop")
            self.send_header("X-Up-Hop", "1")
            self.send_header("Keep-Alive", "timeout=5")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

    do_GET = do_POST = do_PUT = do_HEAD = do_DELETE = _go


@contextmanager
def upstreams():
    """手元の門の試験の組の口と、組の口のほかの口（控えるだけ）を起こす。(組の口の server, ほかの口の server) を渡す。"""
    up = ThreadingHTTPServer(("127.0.0.1", 0), _Upstream)
    other = ThreadingHTTPServer(("127.0.0.1", 0), _Upstream)
    for x in (up, other):
        x.seen, x.go_on, x.daemon_threads = [], threading.Event(), True
        x.handle_error = lambda *a: None                               # 手元の門が切った繋ぎの誤りを出さない
    up.to = f"http://127.0.0.1:{other.server_address[1]}"
    other.to = up.to
    ts = [threading.Thread(target=x.serve_forever, daemon=True) for x in (up, other)]
    for t in ts:
        t.start()
    try:
        yield up, other
    finally:
        for x in (up, other):
            x.go_on.set()
            x.shutdown()
            x.server_close()


# ------------------------------------------------------------------ 偽のブラウザ

class FakeLocator:
    def __init__(self, page, sel):
        self.page, self.sel = page, sel

    def get_attribute(self, name):
        return self.page.pw_type if name == "type" else None

    def evaluate_all(self, js):
        return self.page.unmasked

    def inner_text(self):
        return ""

    def is_visible(self):
        return True


class FakeRoute:
    def __init__(self, method, url):
        self.request = type("R", (), {"method": method, "url": url})()
        self.result = None

    def continue_(self):
        self.result = "continue"

    def abort(self):
        self.result = "abort"


class FakeWS:
    """偽の WebSocket の経路（Playwright の WebSocketRoute の代わり）。"""

    def __init__(self, url):
        self.url = url
        self.closed = False
        self.connected = False

    def close(self, **k):
        self.closed = True          # 本物の同期の API では、扱いの中で呼ぶと戻らない（道具は呼ばない）

    def connect_to_server(self):
        self.connected = True
        return self


class FakeDialog:
    def __init__(self, type_, message):
        self.type, self.message = type_, message
        self.dismissed = False

    def dismiss(self):
        self.dismissed = True


class FakePage:
    def __init__(self, ctx):
        self.ctx = ctx
        self.url = "about:blank"
        self.filled = {}
        self.pw_type = "password"
        self.unmasked = 0
        self.fill_raises = False
        self.after_login = "/pages/index.html"
        self.goto_origin = None      # 移動の先の口を変える（転送の先が別の口のとき）
        self.after_origin = None     # ログインの後の口を変える

    def goto(self, url):
        if self.goto_origin:
            url = self.goto_origin + urlsplit(url).path
        self.url = url

    def wait_for_selector(self, *a, **k):
        pass

    def wait_for_function(self, *a, **k):
        if self.ctx.browser.wait_fails:
            raise TimeoutError("wait_for_function: Timeout")

    def locator(self, sel):
        return FakeLocator(self, sel)

    def fill(self, sel, value, **k):
        if self.fill_raises:
            raise RuntimeError(f"locator.fill: Timeout while filling {sel} with value {value!r}")
        self.filled[sel] = value

    def click(self, sel):
        if self.ctx.fake_request("POST", self.ctx.browser.gk.origin + "/auth/login") != "continue":
            return                                   # 門が止めた（送られない）
        tok = self.ctx.browser.gk.try_login(self.filled.get("#u"), self.filled.get("#p"))
        if tok:
            self.ctx.token = tok
            self.url = (self.after_origin or self.ctx.browser.gk.origin) + self.after_login
        if self.ctx.browser.interrupt_click:
            raise sw.Interrupted("SIGTERM")

    def screenshot(self, path, **k):
        self.masks = [m.sel for m in k.get("mask") or []]
        Path(path).write_bytes(b"\x89PNG fake")


class FakeCtx:
    def __init__(self, browser, kw):
        self.browser = browser
        self.kw = kw
        self.token = None
        self.routes = []
        self.ws_routes = []
        self.ws_opened = []
        self.dialog_handlers = []
        self.failed_handlers = []
        self.console_handlers = []
        self.cookie_urls = []
        self.init_scripts = []
        self.closed = False
        self.pages = []

    @property
    def request(self):
        raise AssertionError("道具は ctx.request を使わない（門を通らず、転送に付いていく）")

    def add_init_script(self, script):
        self.init_scripts.append(script)

    def set_default_timeout(self, ms):
        pass

    def route(self, pattern, fn):
        self.routes.append(fn)

    def route_web_socket(self, url, fn):
        self.ws_routes.append((url, fn))

    def on(self, event, fn):
        if event == "dialog":
            self.dialog_handlers.append(fn)
        if event == "requestfailed":
            self.failed_handlers.append(fn)
        if event == "console":
            self.console_handlers.append(fn)

    def new_page(self):
        p = FakePage(self)
        p.fill_raises = self.browser.fill_raises
        self.pages.append(p)
        return p

    def cookies(self, origin):
        self.cookie_urls.append(origin)
        return [{"name": sw.SESSION_COOKIE, "value": self.token}] if self.token else []

    def clear_cookies(self):
        self.token = None

    def close(self):
        self.closed = True

    # 試験の画面の段が使う
    def fake_request(self, method, url):
        r = FakeRoute(method, url)
        for fn in self.routes:
            fn(r)
        return r.result if self.routes else "continue"

    def fake_ws(self, url):
        """画面が WebSocket を開く。経路が無ければ、そのまま組の口へ繋がる（connected）。"""
        ws = FakeWS(url)
        self.ws_opened.append(ws)
        hit = [fn for match, fn in self.ws_routes if match(url)]
        for fn in hit:
            fn(ws)
        if not hit:
            ws.connect_to_server()
        return ws

    def fake_failed(self, method, url, failure):
        """門を通らない要求（転送の先など）が網の段で止まった。"""
        req = type("Req", (), {"method": method, "url": url, "failure": failure})()
        for fn in self.failed_handlers:
            fn(req)

    def fake_console(self, text):
        """画面（初めの script を含む）が console に出した。"""
        msg = type("Msg", (), {"text": text, "type": "warning"})()
        for fn in self.console_handlers:
            fn(msg)

    def fake_dialog(self, type_, message):
        d = FakeDialog(type_, message)
        for fn in self.dialog_handlers:
            fn(d)
        return d.dismissed


class FakeCtxNoWs(FakeCtx):
    """門に WebSocket を通す口（route_web_socket）の無い、前の版の Playwright の文脈。"""
    route_web_socket = None


class FakeBrowser:
    version = "fake-browser 1.0"

    def __init__(self, gk, fill_raises=False, wait_fails=False, interrupt_click=False, no_ws=False):
        self.gk = gk
        self.fill_raises = fill_raises
        self.wait_fails = wait_fails
        self.interrupt_click = interrupt_click
        self.no_ws = no_ws
        self.contexts = []

    def new_context(self, **kw):
        c = (FakeCtxNoWs if self.no_ws else FakeCtx)(self, kw)
        self.contexts.append(c)
        return c


# ------------------------------------------------------------------ 試験の画面の段のファイル

CASE_STEPS = r'''
import json, os, signal
from pathlib import Path

CFG = json.loads((Path(__file__).parent / "steps.json").read_text(encoding="utf-8"))
KEPT = {}


def try_import():
    """読み込みの道に足した置き場から読み込む（止められても誤りを受け止めて続ける）。"""
    import importlib, sys
    sys.path.insert(0, CFG["lib"])
    try:
        importlib.import_module(CFG["module"])
    except ImportError:
        pass


def case_tool(sw):
    def find_group(work_root):
        if CFG.get("import_in") == "find_group":
            try_import()
        mode = CFG.get("find_group", "record")
        if mode == "crash":
            raise RuntimeError("boom")
        if mode == "manual":
            run_id = (work_root / "app_run" / "state" / "run_id").read_text(encoding="utf-8").strip()
            record = work_root / "app_run" / "runs" / f"{run_id}.json"
            record = None if CFG.get("record") == "none" else Path(CFG.get("record", record))
            return sw.Group(CFG.get("run_id", run_id), record, CFG["origins"], CFG["login"],
                            config_root=CFG.get("raw_config_root"), info=CFG.get("info", {}))
        if mode == "manual_serve":                # 起動の土台の記録を、照らさずに組にする（道具の照らし直しを試す）
            root = Path(CFG["serve_config_root"])
            home = root.parent / ".state" / "serve"
            run_id = CFG.get("run_id") or (home / "state" / "run_id").read_text(encoding="utf-8").strip()
            record = Path(CFG.get("record", home / "runs" / f"{run_id}.json"))
            given = CFG.get("given_config_root", str(root))
            return sw.Group(run_id, record, CFG["origins"], CFG["login"],
                            config_root=None if given is None else Path(given), info={})
        if mode == "serve":                       # 起動の土台の記録を読む（組の印は照らさない形）
            rr = sw.read_run_record(work_root, roles={"ui": "ui_port", "gdm": "gdm_port"}, alive=lambda pid, rid: True,
                                    config_root=Path(CFG["serve_config_root"]))
            KEPT["origins"], KEPT["info"] = rr.origins, {"commit": "abc"}
            return sw.Group(rr.run_id, rr.path, rr.origins, rr.origins["gdm"], config_root=rr.config_root,
                            info=KEPT["info"])
        rr = sw.read_run_record(work_root, roles={"ui": "ui_port", "gdm": "gdm_port"}, alive=lambda pid, rid: True)
        root = Path(CFG["config_root"]) if CFG.get("config_root") else None
        KEPT["origins"], KEPT["info"] = rr.origins, {"commit": "abc"}
        return sw.Group(rr.run_id, rr.path, rr.origins, rr.origins["gdm"], config_root=root, info=KEPT["info"])

    def look(run, ctx, page):
        page.goto(run.group.login + "/pages/index.html")
        mode = CFG.get("look", "ok")
        got = {}
        if mode in ("proxy_read", "proxy_write"):  # ブラウザが門（route）を通さずに送った形（手元の門へ直に送る）
            import base64, http.client
            px = ctx.kw["proxy"]
            auth = "Basic " + base64.b64encode(f"{px['username']}:{px['password']}".encode()).decode()
            conn = http.client.HTTPConnection("127.0.0.1", int(px["server"].rsplit(":", 1)[1]), timeout=10)
            write = mode == "proxy_write"
            conn.request("POST" if write else "GET",
                         run.group.login + ("/api/save?token=q-Secret-1" if write else "/auth/state"),
                         body=b"x" if write else None, headers={"Proxy-Authorization": auth})
            got["proxy_status"] = conn.getresponse().status
            conn.close()
        if mode == "fail":
            raise sw.StepFailed("見えない", {"n": 1}, notice=CFG.get("notice"))
        if mode == "write":
            ctx.fake_request("POST", run.group.login + "/api/save?x=1")
        if mode == "other":
            ctx.fake_request("GET", "http://127.0.0.1:1/x")
        if mode == "dialog":
            ctx.fake_dialog("confirm", "消しますか")
        if mode == "interrupt":
            raise sw.Interrupted("SIGTERM")
        if mode == "signal":
            os.kill(os.getpid(), signal.SIGTERM)
        if mode == "crash":
            raise RuntimeError("boom")
        if mode == "touch":
            (Path(run.args.work_root) / "data.txt").write_text("changed", encoding="utf-8")
        if mode == "probe":
            ctx.fake_request("GET", run.group.login + "/probe")
        if mode == "odd_name":
            (Path(run.args.work_root) / "odd-\udcff").write_bytes(b"x")
        if mode == "prewrite":
            (run.walk.out / "walk.json").write_text("{}", encoding="utf-8")
        if mode == "odd_place":
            KEPT["places"]["w2"] = (123, ())
        if mode == "broken_steps":
            run.walk.steps.append(object())
        if mode == "login_post":
            ctx.fake_request("POST", run.group.login + "/auth/login")
        if mode == "websocket":
            ctx.fake_ws(run.group.login.replace("http://", "ws://") + "/ws/live?token=q-Secret-1")
        if mode == "blocked":
            ctx.fake_console(sw.BLOCKED_MARK + "WebSocketStream")
        if mode == "leaving":                     # 離れる途中の文書の断りを、移った先の文書が出し直す
            ctx.fake_console(sw.BLOCKED_MARK + "1-77:sendBeacon")
            ctx.fake_console(sw.BLOCKED_MARK + "2-78:keepalive")
            ctx.fake_console(sw.BLOCKED_MARK + "1-77:sendBeacon")
        if mode == "outside":
            ctx.fake_failed("GET", "http://u-Secret-1:p-Secret-1@127.0.0.1:1/leak?k=q-Secret-1",
                            "net::ERR_PROXY_CONNECTION_FAILED")
        if mode == "import":                      # 流れの間の読み込み
            try_import()
        shot = run.walk.shot(page, "top")
        return {"screens": [shot], "env": sorted(os.environ), "masks": page.masks, **got}

    def walk(run):
        if CFG.get("split_close"):
            ctx = run.new_context()
            page = ctx.new_page()
            run.step("login", lambda: run.login(ctx, page))
            other = run.new_context()
            if CFG["split_close"] == "login_first":
                run.close(ctx)
                run.close(other, logout=True)
            elif CFG["split_close"] == "other_first":
                run.close(other, logout=True)
                run.close(ctx)
            else:                                   # ログインした文脈は開いたまま
                run.close(other, logout=True)
            return
        ctx = run.new_context()
        try:
            page = ctx.new_page()
            if CFG.get("first_unmasked"):
                page.pw_type = "text"
            ok = run.step("login", lambda: run.login(ctx, page)) if CFG.get("call_login", True) else True
            for s in run.steps:
                if not ok:
                    break
                ok = run.step(s, lambda: look(run, ctx, page))
            if CFG.get("relogin") == "same":
                page2 = ctx.new_page()
                run.step("again", lambda: run.login(ctx, page2))
        finally:
            run.close(ctx, logout=True)
        if CFG.get("relogin") == "new":
            ctx2 = run.new_context()
            try:
                page2 = ctx2.new_page()
                run.step("again", lambda: run.login(ctx2, page2))
            finally:
                run.close(ctx2, logout=True)

    def verdict(method, url, origins, login_open):
        from urllib.parse import urlsplit
        if CFG.get("verdict") == "crash":
            raise RuntimeError("boom")
        if CFG.get("verdict") == "crash_probe" and urlsplit(url).path == "/probe":
            raise RuntimeError("boom")
        if CFG.get("verdict") == "open":
            return None
        if method == "POST" and urlsplit(url).path == "/auth/login" and login_open:
            return None
        return None if method in ("GET", "HEAD") else "write"

    def finish(run):
        return [CFG["finish"]] if CFG.get("finish") else []

    def add(ap):
        if CFG.get("add_arguments") == "crash":
            raise RuntimeError("boom")
        ap.add_argument("--product", required=True)

    def check(args):
        if CFG.get("check_args") == "crash":
            raise RuntimeError("boom")
        if args.product.startswith("-"):
            raise sw.Stop("--product が読めない")

    def preflight(args, work_root, group, steps):
        mode = CFG.get("preflight")
        if mode == "stop":
            raise sw.Stop("始める前の案件の照らしで止めた")
        if mode == "crash":
            raise RuntimeError("boom")
        if mode == "widen":
            group.origins["more"] = "http://127.0.0.1:1"
        if mode == "widen_kept":
            KEPT["origins"]["more"] = "http://127.0.0.1:1"
            KEPT["info"]["commit"] = "changed"

    class Odd:
        def __str__(self):
            raise RuntimeError("no text")

        __repr__ = __str__

    def record_fields(args):
        mode = CFG.get("record_fields")
        if mode == "crash":
            raise RuntimeError("boom")
        if mode == "list":
            return ["product"]
        if mode == "odd_values":
            return {"product": args.product, "where": Path("/x/y"), ("t", 1): "tuple-key"}
        if mode == "unwritable":
            return {"product": args.product, "odd": {Odd(): 1}}
        return {"product": args.product}

    def needs_login(steps):
        if CFG.get("needs_login") == "crash":
            raise RuntimeError("boom")
        return CFG.get("needs_login", True)

    def watched(work_root, group):
        mode = CFG.get("watched")
        if mode == "crash":
            raise RuntimeError("boom")
        if mode == "list":
            return [str(work_root)]
        if mode == "odd":
            return {"w": (123, ())}
        KEPT["places"] = {"work_root": (work_root, ("app_run",))}
        return KEPT["places"]

    return sw.CaseTool(
        description="試験の画面の段",
        steps=("look", "extra"),
        not_in_all=("extra",),
        find_group=find_group,
        walk=walk,
        add_arguments=add,
        check_args=check,
        needs_login=needs_login,
        preflight=preflight,
        verdict=verdict,
        watched=watched,
        record_fields=record_fields,
        finish=finish,
    )
'''


class Case:
    """案件のフォルダの形（顧客 Repository・作業ルート・合言葉・.cache・Playwright の置き場）を一時の場所に作る。

    serve が無ければ、前の起動の命令の組の記録（作業ルートの app_run/）を作る。serve に記録の形の版（1・2）を渡すと、
    撮像側の Core の製品の起動の土台の組の記録（設定の置き場所 `config/` の親の `.state/serve/`）を作り、作業ルートの
    app_run/ は作らない（画面の段は既定で起動の土台の記録を読む）。
    """

    def __init__(self, gk, cfg=None, serve=None):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.case = root / "case"
        self.serve = serve
        self.config_root = self.case / "config"
        self.home = self.case / ".state" / "serve"
        if serve is not None:
            cfg = {"find_group": "serve", "serve_config_root": str(self.config_root), **(cfg or {})}
        self.repo = self.case / "customer-repo"
        (self.repo / ".git").mkdir(parents=True)
        (self.repo / "dev").mkdir()
        for d in (self.case, self.repo, self.repo / "dev"):   # 置き場と上の置き場の照らしが、流す人の umask と群に依らないように
            os.chmod(d, 0o755)
        self.steps = self.repo / "dev" / "screen_steps.py"
        self.steps.write_text(CASE_STEPS, encoding="utf-8")
        os.chmod(self.steps, 0o644)
        (self.repo / "dev" / "steps.json").write_text(json.dumps(cfg or {}), encoding="utf-8")
        (self.case / ".cache").mkdir()
        sec = self.case / ".secrets"
        sec.mkdir(mode=0o700)
        os.chmod(sec, 0o700)
        self.secret = sec / "agent"
        fd = os.open(self.secret, os.O_WRONLY | os.O_CREAT, 0o600)
        os.write(fd, f"{USER}\n{PASSWORD}\n".encode())
        os.close(fd)
        os.chmod(self.secret, 0o600)
        self.pw = root / "pw"
        (self.pw / "browsers").mkdir(parents=True)
        (self.pw / "fonts.conf").write_text("<fontconfig/>", encoding="utf-8")
        self.work = self.case / "work"
        self.make_state()
        self.write_record({})
        (self.work / "data.txt").write_text("data", encoding="utf-8")

    def make_state(self):
        """状態の印（run_id と役ごとの PID の印）と、記録の置き場を作る。"""
        if self.serve is None:
            st = self.work / "app_run" / "state"
        else:
            self.work.mkdir(parents=True, exist_ok=True)
            self.config_root.mkdir(parents=True, exist_ok=True)
            st = self.home / "state"
        st.mkdir(parents=True)
        (st / "run_id").write_text(RUN + "\n", encoding="utf-8")
        for role, pid in self.pids.items():
            (st / f"{role}.pid").write_text(f"{pid}\n", encoding="utf-8")
        if self.serve is not None:
            (st / "serve.pid").write_text(f"{os.getpid()}\n", encoding="utf-8")
        (st.parent / "runs").mkdir()

    def serve_paths(self, **change):
        """起動の土台の記録の paths（形の版 2 は repo と machine を持つ）。"""
        paths = {"config_root": str(self.config_root), "work_root": str(self.work), "serve_home": str(self.home)}
        if self.serve == 2:
            paths.update(repo=str(self.repo), machine=str(self.case / "machines" / "dev.yaml"))
        paths.update(change)
        return {k: v for k, v in paths.items() if v is not None}

    def record_path(self):
        if self.serve is None:
            return self.work / "app_run" / "runs" / f"{RUN}.json"
        return self.home / "runs" / f"{RUN}.json"

    def write_record(self, change):
        listen = {"host": "127.0.0.1", "ui_port": self.ui_port(), "gdm_port": self.gk_port}
        if self.serve is None:
            rec = {"result": "started", "dev": True, "mode": "demo", "paths": {"work_root": str(self.work)},
                   "pids": dict(self.pids), "listen": listen}
        else:                                    # 撮像側の launch_base/children.py の Supervisor.write_record の形
            rec = {"schema_version": self.serve, "run_id": RUN, "started_at": "2026-12-11T00:00:00Z",
                   "result": "started", "launcher": "product-x", "mode": "dev", "usable_as_validation": False,
                   "core": {}, "config_env": "MIRUME_DEV_CONFIG", "dev_license_pubkey": True, "listen": listen,
                   "product_app": None, "product": {}, "env_not_passed": [], "paths": self.serve_paths(),
                   "notes": [], "pids": dict(self.pids), "serve_pid": os.getpid(),
                   "logs": {r: str(self.home / "logs" / f"{RUN}.{r}.log") for r in ("ui", "gdm")},
                   "cwd": str(self.home / "cwd" / RUN)}
        rec.update(change)
        rec = {k: v for k, v in rec.items() if v is not DROP}
        self.record_path().write_text(json.dumps(rec), encoding="utf-8")

    gk_port = 0
    pids = {"ui": 111, "gdm": 222}

    def ui_port(self):
        return self.gk_port + 1 if self.gk_port < 65535 else self.gk_port - 1

    def argv(self, *extra):
        return ["--case-steps", str(self.steps), "--work-root", str(self.work), "--secret", str(self.secret),
                "--playwright-dir", str(self.pw), "--product", "p1", *extra]

    def all_text(self) -> str:
        out = []
        for base in (self.work / "app_run", self.home, self.case / ".cache"):
            for p in base.rglob("*"):
                if p.is_file():
                    out.append(p.read_bytes().decode("utf-8", "replace"))
        return "\n".join(out)

    def walk_json(self) -> dict:
        found = sorted((self.work / "app_run" / "screen_walk").glob("*/walk.json"))
        return json.loads(found[-1].read_text(encoding="utf-8"))

    def close(self):
        self.tmp.cleanup()


def run_main(case, gk, *extra, fill_raises=False, env=None, wait_fails=False, interrupt_click=False, no_ws=False):
    browser = FakeBrowser(gk, fill_raises=fill_raises, wait_fails=wait_fails, interrupt_click=interrupt_click,
                          no_ws=no_ws)

    @contextmanager
    def launch(pw_dir):
        yield browser

    out, err = io.StringIO(), io.StringIO()
    old = dict(os.environ)
    if env:
        os.environ.update(env)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = sw.main(case.argv(*extra), launch=launch)
    finally:
        os.environ.clear()
        os.environ.update(old)
    return code, out.getvalue(), err.getvalue(), browser


# ------------------------------------------------------------------ 試験

class SecretTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name) / "s"
        self.d.mkdir(mode=0o700)
        os.chmod(self.d, 0o700)
        self.f = self.d / "agent"

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, data: bytes, mode=0o600):
        self.f.write_bytes(data)
        os.chmod(self.f, mode)

    def test_reads_two_lines_and_never_shows_values(self):
        self.write(f"{USER}\r\n{PASSWORD}\n".encode())
        s = sw.read_secret(self.f)
        for shown in (repr(s), str(s), f"{s}", f"{[s]}"):
            self.assertNotIn(USER, shown)
            self.assertNotIn(PASSWORD, shown)
        with self.assertRaises(TypeError):
            pickle.dumps(s)

    def test_refuses_without_reading(self):
        cases = [
            (b"only-one-line\n", 0o600, "2 行"),
            (f"{USER}\n{PASSWORD}\nthird\n".encode(), 0o600, "2 行"),
            (f"{USER}\n\n".encode(), 0o600, "2 行"),
            (f"{USER}\n{PASSWORD}\n".encode(), 0o640, "本人だけ"),
            (f"{USER}\n{PASSWORD}\n".encode(), 0o604, "本人だけ"),
            (b"\xff\xfe\n\x00\n", 0o600, "UTF-8"),
            (b"a" * (sw.SECRET_MAX_BYTES + 1), 0o600, "大きすぎ"),
        ]
        for data, mode, why in cases:
            with self.subTest(why=why, mode=oct(mode)):
                self.write(data, mode)
                with self.assertRaises(sw.Stop) as cm:
                    sw.read_secret(self.f)
                self.assertIn(why, str(cm.exception))
                self.assertNotIn(PASSWORD, str(cm.exception))
                self.assertNotIn(USER, str(cm.exception))

    def test_refuses_link_relative_and_open_dir(self):
        self.write(f"{USER}\n{PASSWORD}\n".encode())
        link = self.d / "link"
        link.symlink_to(self.f)
        with self.assertRaises(sw.Stop):
            sw.read_secret(link)
        with self.assertRaises(sw.Stop):
            sw.read_secret(Path("relative/agent"))
        os.chmod(self.d, 0o750)
        try:
            with self.assertRaises(sw.Stop) as cm:
                sw.read_secret(self.f)
            self.assertIn("置き場", str(cm.exception))
        finally:
            os.chmod(self.d, 0o700)


class PartsTest(unittest.TestCase):
    def test_parse_steps(self):
        steps, not_all = ("a", "b", "c"), ("c",)
        self.assertEqual(sw.parse_steps("all", steps, not_all), ["a", "b"])
        self.assertEqual(sw.parse_steps("c,a", steps, not_all), ["a", "c"])
        for bad in ("", "x", "a,x", ","):
            with self.subTest(bad=bad), self.assertRaises(sw.Stop):
                sw.parse_steps(bad, steps, not_all)

    def test_private_dir_makes_missing_parents_700(self):
        with tempfile.TemporaryDirectory() as t:
            old = os.umask(0o022)
            try:
                p = sw.private_dir(Path(t) / "a" / "b" / "c")
            finally:
                os.umask(old)
            for d in (Path(t) / "a", Path(t) / "a" / "b", p):
                self.assertEqual(stat.S_IMODE(os.stat(d).st_mode), 0o700, d)
            self.assertEqual(stat.S_IMODE(os.stat(t).st_mode) & 0o700, 0o700)

    def test_clean_environ_keeps_only_named(self):
        env = {"PATH": "/bin", "HOME": "/h", "DEBUG": "pw:api", "PWDEBUG": "1", "NODE_OPTIONS": "--x",
               "MIRUME_SECRET": PASSWORD}
        got = sw.clean_environ(env, Path("/b"), Path("/t"))
        self.assertEqual(set(got), {"PATH", "HOME", "PLAYWRIGHT_BROWSERS_PATH", "TMPDIR"})
        self.assertNotIn(PASSWORD, json.dumps(sw.browser_env(got, Path("/pw"))))

    def test_gate_only_group_origins_and_case_verdict(self):
        held = []
        g = sw.Gate(("http://127.0.0.1:8100",), held,
                    lambda m, u, o, lo: None if m == "GET" else "write")
        for method, url, want in [
            ("GET", "http://127.0.0.1:8100/pages/x.html", "continue"),
            ("GET", "data:image/png;base64,AA", "continue"),
            ("POST", "http://127.0.0.1:8100/api/save?token=abc", "abort"),
            ("GET", "http://127.0.0.1:8000/pages/x.html?q=1", "abort"),
            ("GET", "https://example.com/x?y=2", "abort"),
        ]:
            r = FakeRoute(method, url)
            g(r)
            self.assertEqual(r.result, want, (method, url))
        self.assertEqual([h["why"] for h in held], ["write", "other-origin", "other-origin"])
        self.assertEqual(held[0]["where"], "/api/save")            # 問い合わせの値は残さない
        self.assertEqual(held[1]["where"], "http://127.0.0.1:8000")
        self.assertNotIn("abc", json.dumps(held))

    def test_gate_case_verdict_cannot_open_other_origin(self):
        g = sw.Gate(("http://127.0.0.1:8100",), [], lambda *a: None)
        r = FakeRoute("GET", "http://127.0.0.1:8200/")
        g(r)
        self.assertEqual(r.result, "abort")

    def test_gate_keeps_its_own_origin_check(self):
        saved = (sw.origin_verdict, sw._origin)
        sw.origin_verdict = lambda *a: None
        sw._origin = lambda url: "http://127.0.0.1:8100"
        try:
            g = sw.Gate(("http://127.0.0.1:8100",), [], lambda *a: None)
            r = FakeRoute("GET", "http://127.0.0.1:8200/")
            g(r)
            self.assertEqual(r.result, "abort")
        finally:
            sw.origin_verdict, sw._origin = saved

    def test_gate_closes_login_outside_login(self):
        o = "http://127.0.0.1:8100"
        held = []
        g = sw.Gate((o,), held)
        for method, url, want in [("POST", o + "/auth/login", "abort"), ("POST", o + "/auth/login/", "abort"),
                                  ("PUT", o + "/auth/login", "abort"), ("GET", o + "/auth/login", "continue"),
                                  ("POST", o + "/api/x", "continue")]:
            r = FakeRoute(method, url)
            g(r)
            self.assertEqual(r.result, want, (method, url))
        self.assertEqual({h["why"] for h in held}, {"login-closed"})
        g.login_open = True
        r = FakeRoute("POST", o + "/auth/login")
        g(r)
        self.assertEqual(r.result, "continue")

    def test_gate_decides_one_at_a_time(self):
        seen = []
        g = sw.Gate(("http://127.0.0.1:8100",), [], lambda *a: seen.append(g.lock.locked()))
        self.assertIsNone(g.why("GET", "http://127.0.0.1:8100/x"))
        self.assertEqual(seen, [True])           # 決め方は錠の中で呼ぶ（ブラウザの中の門と手元の門の thread が重ならない）
        g.proxied("write", "POST", "/x")
        self.assertEqual(g.held, [{"why": "write", "method": "POST", "where": "/x", "via": "proxy"}])
        self.assertFalse(g.lock.locked())

    def test_gate_verdict_error_holds(self):
        def broken(*a):
            raise RuntimeError("x")
        held = []
        g = sw.Gate(("http://127.0.0.1:8100",), held, broken)
        r = FakeRoute("GET", "http://127.0.0.1:8100/pages/x.html")
        g(r)
        self.assertEqual(r.result, "abort")
        self.assertEqual(held[0]["why"], "verdict-error")

    def test_direct_only_this_group(self):
        for url, origins in [
            ("http://example.com:80/auth/logout", ("http://example.com:80",)),
            ("https://127.0.0.1:8100/auth/logout", ("https://127.0.0.1:8100",)),
            ("http://127.0.0.1:8000/auth/logout", ("http://127.0.0.1:8100",)),
        ]:
            with self.subTest(url=url), self.assertRaises(ValueError):
                sw.direct("POST", url, {}, origins=origins)

    def test_direct_does_not_follow_redirects(self):
        for code in (301, 302, 303, 307, 308):
            for method in ("GET", "POST"):
                with self.subTest(code=code, method=method), redirecting(code) as (origin, seen):
                    with self.assertRaises(OSError):
                        sw.direct(method, origin + "/auth/state", {"Cookie": f"{sw.SESSION_COOKIE}=tok-1"},
                                  origins=(origin,))
                    self.assertEqual(seen, [])           # 転送の先へは何も送らない（Cookie も）

    def test_gate_refuses_websocket_and_keeps_only_path(self):
        held = []
        g = sw.Gate(("http://127.0.0.1:8100",), held, verdict=lambda *a: None)   # 決め方が何でも通しても
        same, other = FakeWS("ws://127.0.0.1:8100/ws/live?token=q-Secret-1"), FakeWS("wss://example.com/x?k=v")
        g.websocket(same)
        g.websocket(other)
        self.assertFalse(same.closed or other.closed)    # 扱いの中で Playwright の待つ形の API を呼ばない
        self.assertFalse(same.connected or other.connected)
        self.assertEqual(held, [{"why": "websocket", "method": "WEBSOCKET", "where": "/ws/live"},
                                {"why": "websocket", "method": "WEBSOCKET", "where": "wss://example.com"}])
        self.assertNotIn("q-Secret-1", json.dumps(held))

        class Odd:
            @property
            def url(self):
                raise RuntimeError("closed")

            def close(self):
                raise RuntimeError("closed")

        g.websocket(Odd())                               # 読めない・閉じられないときも止めた扱い
        self.assertEqual(held[-1]["why"], "websocket")

    def test_held_where_keeps_no_userinfo_or_query(self):
        o = ("http://127.0.0.1:8100",)
        for url, want in [
            ("http://127.0.0.1:8100/api/x?token=q-Secret-1", "/api/x"),
            ("ws://127.0.0.1:8100/ws/live?token=q-Secret-1", "/ws/live"),
            ("http://u-Secret-1:p-Secret-1@127.0.0.1:8100/x?q=q-Secret-1", "http://127.0.0.1:8100"),
            ("https://u-Secret-1:p-Secret-1@example.com/x?q=q-Secret-1", "https://example.com"),
            ("wss://u-Secret-1@example.com:8443/x", "wss://example.com:8443"),
            ("http://[::1]:9000/x", "http://[::1]:9000"),
            ("http://127.0.0.1:99999/x", "http://127.0.0.1"),
        ]:
            with self.subTest(url=url):
                self.assertEqual(sw.held_where(url, o), want)
        held = []
        g = sw.Gate(o, held)
        r = FakeRoute("GET", "http://u-Secret-1:p-Secret-1@127.0.0.1:8200/x?q=q-Secret-1")
        g(r)
        g.websocket(FakeWS("ws://u-Secret-1:p-Secret-1@127.0.0.1:8200/x?q=q-Secret-1"))
        self.assertEqual([h["where"] for h in held], ["http://127.0.0.1:8200", "ws://127.0.0.1:8200"])
        self.assertNotIn("Secret", json.dumps(held))

    def test_gate_records_only_network_stops(self):
        held = []
        g = sw.Gate(("http://127.0.0.1:8100",), held)
        mk = lambda url, failure: type("Req", (), {"method": "GET", "url": url, "failure": failure})()   # noqa: E731
        g.failed(mk("http://127.0.0.1:8100/pages/x.html", "net::ERR_ABORTED"))      # 門が止めた・画面が止めた
        g.failed(mk("http://127.0.0.1:8200/x", None))
        self.assertEqual(held, [])
        g.failed(mk("http://u-Secret-1@127.0.0.1:8200/leak?k=q-Secret-1", "net::ERR_PROXY_CONNECTION_FAILED"))
        self.assertEqual(held, [{"why": "outside", "method": "GET", "where": "http://127.0.0.1:8200"}])

        class Odd:
            @property
            def failure(self):
                raise RuntimeError("closed")

        g.failed(Odd())                                  # 読めなくても、止まった扱いで残す
        self.assertEqual(held[-1]["why"], "outside")

    def test_new_context_sends_everything_through_the_proxy_and_stops_other_channels(self):
        held_ports = [unused_port() for _ in range(2)]                # 組の口の代わり（試験が持つ、待ち受けない口）
        self.addCleanup(lambda: [x.close() for x, _ in held_ports])
        origins = tuple(f"http://127.0.0.1:{n}" for _, n in held_ports)
        b = FakeBrowser(None)
        run = sw.Run(None, None, None, [], None, None, sw.Session(origins[0]), sw.Gate(origins, []), {}, ())
        run.browser = b
        ctx = run.new_context()
        ctx2 = run.new_context()
        try:
            kw = ctx.kw
            port = run.proxy.port
            # どの口への要求も（この機械の口と組の口も）手元の門を通す。proxy を通さずに送る口は書かない
            self.assertEqual(kw["proxy"], {"server": f"http://127.0.0.1:{port}", "bypass": "<-loopback>",
                                           "username": run.proxy.user, "password": run.proxy.password})
            self.assertEqual(ctx2.kw["proxy"], kw["proxy"])          # 門は 1 つを使い回す
            # 資格は流れごとの無作為の物で、表示しても写しても出ない
            other = sw.GateProxy(sw.Gate(origins, []))
            try:
                self.assertNotEqual((other.user, other.password), (run.proxy.user, run.proxy.password))
            finally:
                other.close()
            self.assertGreaterEqual(min(len(run.proxy.user), len(run.proxy.password)), 32)
            for shown in (repr(run.proxy), str(run.proxy), f"{[run.proxy]}"):
                self.assertNotIn(run.proxy.password, shown)
                self.assertNotIn(run.proxy.user, shown)
            with self.assertRaises(TypeError):
                pickle.dumps(run.proxy)
            self.assertEqual(kw["service_workers"], "block")
            self.assertEqual(ctx.init_scripts, [sw.NO_OTHER_CHANNELS])
            for name in ("Worker", "SharedWorker", "WebSocketStream", "RTCPeerConnection", "webkitRTCPeerConnection",
                         "WebTransport", "fetchLater"):
                self.assertIn(name, sw.BLOCKED_APIS)
                self.assertIn(json.dumps(name), sw.NO_OTHER_CHANNELS)
            self.assertIn(json.dumps(sw.BLOCKED_MARK), sw.NO_OTHER_CHANNELS)
            self.assertEqual(sw.BLOCKED_NAVIGATOR, ("sendBeacon",))
            self.assertIn(json.dumps(list(sw.BLOCKED_NAVIGATOR)), sw.NO_OTHER_CHANNELS)
            self.assertIn(json.dumps(sw.KEEPALIVE), sw.NO_OTHER_CHANNELS)
            self.assertEqual(sw.BLOCKED_NAMES, sw.BLOCKED_APIS + ("sendBeacon", "keepalive"))
            script = sw.NO_OTHER_CHANNELS
            # strict にする（画面の関数が `.caller` で中の関数を取れない）
            self.assertTrue(script.startswith('(() => {\n  "use strict";\n'))
            # 置き換えた口は、画面が置き換え直せない
            self.assertIn("{value: value, writable: false, configurable: false, enumerable: enumerable}", script)
            self.assertIn("lock(globalThis, name, function () { throw refuse(name); }, false);", script)
            # sendBeacon は Navigator.prototype の持ち物（窓の持ち物の並びとは別に置き換える）
            self.assertIn("lock(Navigator.prototype, name, function () { throw refuse(name); }, true);", script)
            # fetch・Request は入口だけを包み、keepalive の要求は知らせて断る。元の口と照らしの getter は、包む前に控える
            first = script.index('lock(globalThis, "Request"')
            for kept in ("const nativeFetch = globalThis.fetch, NativeRequest = globalThis.Request",
                         'const keepaliveOf = Object.getOwnPropertyDescriptor(NativeRequest.prototype, "keepalive").get;',
                         "const call = Function.prototype.call.bind(Function.prototype.call);",
                         "const construct = Reflect.construct;"):
                self.assertLess(script.index(kept), first, kept)
            self.assertIn('lock(globalThis, "Request", Request, false);', script)
            self.assertIn('lock(NativeRequest.prototype, "constructor", Request, false);', script)
            self.assertIn("const request = construct(target, args, newTarget);\n"
                          "      if (call(keepaliveOf, request)) throw refuse(keepaliveName);", script)
            self.assertIn('lock(globalThis, "fetch", function fetch(input) {', script)
            self.assertIn("request = new NativeRequest(input, arguments[1]);", script)
            self.assertIn("if (call(keepaliveOf, request)) {\n      return PromiseReject(refuse(keepaliveName));", script)
            self.assertIn("return call(nativeFetch, globalThis, request);", script)    # ほかの送りは、作った要求を元の fetch へ
            # 引数の無い fetch は、元の fetch に渡す（元のとおり、引数が足りないと断る）
            no_arg = "if (arguments.length === 0) return call(nativeFetch, globalThis);"
            self.assertIn(no_arg, script)
            self.assertLess(script.index(no_arg), script.index("request = new NativeRequest(input, arguments[1]);"))
            # 知らせの console と localStorage の口は、画面の script より先に（初めの script が流れたときに）控え、断る口と
            # 知らせ直しの中ではそれを使う
            self.assertIn("const tell = console.warn.bind(console);", script)
            self.assertLess(script.index("const tell = console.warn.bind(console);"), script.index("for (const name of names)"))
            self.assertLess(script.index("const getItem = SP.getItem, setItem = SP.setItem, removeItem = SP.removeItem"),
                            script.index("for (const name of names)"))
            self.assertNotIn("console.warn(", script)
            self.assertNotIn("localStorage.", script)
            # 断るたびに、印つきで知らせ、同じ origin の localStorage にも残す（離れる途中の文書の知らせは道具に届かない）
            self.assertIn('try { tell(key + ":" + name); } catch (e) {}\n'
                          "    if (store) { try { call(setItem, store, key, name); } catch (e) {} }", script)
            # 記録の受け渡しの置き場は、同じ origin の窓と文書の間で分け合う localStorage（sessionStorage は窓ごと）
            self.assertIn("const store = (() => { try { return globalThis.localStorage; } catch (e) { return null; } })();",
                          script)
            self.assertNotIn("sessionStorage", script)
            # 掃く輪は、置き場の終わりの鍵から 0 番の鍵まで、どれも見る
            self.assertIn("for (let i = call(lengthOf, store) - 1; i >= 0; i--) {", script)
            self.assertEqual(script.count("for (let i = "), 1)
            # 残った知らせは、文書が出来たときと storage の知らせで出して消す
            self.assertIn("  sweep();\n  addEventListener(\"storage\", sweep, true);", script)
            self.assertIn("call(removeItem, store, key);\n        if (name !== null) tell(key + \":\" + name);", script)
            self.assertEqual(len(ctx.failed_handlers), 1)
            self.assertEqual(len(ctx.console_handlers), 1)
            ctx.fake_console(sw.BLOCKED_MARK + "RTCPeerConnection")
            self.assertEqual([h["why"] for h in run.failing()], ["blocked-api"])
            ctx.fake_failed("GET", "http://127.0.0.1:9/x", "net::ERR_PROXY_CONNECTION_FAILED")
            self.assertEqual([h["why"] for h in run.failing()], ["blocked-api", "outside"])
            # 手元の門は待ち受け、資格の無い送りには 407 を返す（どこにも送らず、記録しない）
            status, headers, _ = via_proxy(port, "GET", origins[0] + "/x", auth=None)
            self.assertEqual((status, headers.get("Proxy-Authenticate")), (407, sw.PROXY_REALM))
            self.assertEqual([h["why"] for h in run.failing()], ["blocked-api", "outside"])
        finally:
            run.release()
        with self.assertRaises(ConnectionRefusedError):              # 止めた後は、待ち受けていない
            socket.create_connection(("127.0.0.1", port), timeout=5).close()
        run.release()                                                # 2 度呼んでもよい

    def test_gate_records_only_blocked_api_notices(self):
        held = []
        g = sw.Gate(("http://127.0.0.1:8100",), held)
        msg = lambda text: type("Msg", (), {"text": text})()   # noqa: E731
        for text in ("hello", "WebSocketStream", None, 3, " " + sw.BLOCKED_MARK + "Worker"):
            g.blocked(msg(text))
        self.assertEqual(held, [])
        g.blocked(msg(sw.BLOCKED_MARK + "WebSocketStream"))
        g.blocked(msg(sw.BLOCKED_MARK + "q-Secret-1"))          # 決めた名前のほかは残さない
        self.assertEqual(held, [{"why": "blocked-api", "method": "API", "where": "WebSocketStream"},
                                {"why": "blocked-api", "method": "API", "where": "?"}])
        # 断りの印つきの知らせ。同じ印の 2 度目（離れる途中の文書の分を、ほかの文書が出した）は残さない。印は記録しない
        held.clear()
        g.blocked(msg(sw.BLOCKED_MARK + "3-418:sendBeacon"))
        g.blocked(msg(sw.BLOCKED_MARK + "3-418:sendBeacon"))
        g.blocked(msg(sw.BLOCKED_MARK + "4-418:keepalive"))
        g.blocked(msg(sw.BLOCKED_MARK + "3-419:keepalive"))
        g.blocked(msg(sw.BLOCKED_MARK + "q-Secret-2:k-Secret-3"))
        g.blocked(msg(sw.BLOCKED_MARK + "q-Secret-2:k-Secret-3"))
        self.assertEqual(held, [{"why": "blocked-api", "method": "API", "where": "sendBeacon"},
                                {"why": "blocked-api", "method": "API", "where": "keepalive"},
                                {"why": "blocked-api", "method": "API", "where": "keepalive"},
                                {"why": "blocked-api", "method": "API", "where": "?"}])
        self.assertNotIn("Secret", json.dumps(held))
        self.assertNotIn("418", json.dumps(held))
        g2 = sw.Gate(("http://127.0.0.1:8100",), [])                # 印は、門ごと（流れごと）に覚える
        g2.blocked(msg(sw.BLOCKED_MARK + "3-418:sendBeacon"))
        self.assertEqual(len(g2.held), 1)
        held.clear()

        class Odd:
            @property
            def text(self):
                raise RuntimeError("closed")

        g.blocked(Odd())
        self.assertEqual(held, [])

    def test_chromium_launch_stops_webrtc_udp_and_fetch_later(self):
        seen = {}

        class FakeChromium:
            def launch(self, **kw):
                seen.update(kw)
                return type("B", (), {"close": lambda self: None})()

        @contextmanager
        def fake_sync_playwright():
            yield type("P", (), {"chromium": FakeChromium()})()

        mod = type(sys)("playwright.sync_api")
        mod.sync_playwright = fake_sync_playwright
        pkg = type(sys)("playwright")
        pkg.sync_api = mod
        saved = {k: sys.modules.get(k) for k in ("playwright", "playwright.sync_api")}
        sys.modules.update({"playwright": pkg, "playwright.sync_api": mod})
        try:
            with sw.chromium(Path("/pw")):
                pass
        finally:
            for k, v in saved.items():
                if v is None:
                    sys.modules.pop(k, None)
                else:
                    sys.modules[k] = v
        self.assertIn("--force-webrtc-ip-handling-policy=disable_non_proxied_udp", seen["args"])
        self.assertIn("--disable-blink-features=FetchLaterAPI", seen["args"])
        # Playwright が既定で渡す --disable-features・--enable-features の並びを置き換えない
        self.assertFalse([a for a in seen["args"] if a.startswith(("--disable-features", "--enable-features"))])
        self.assertEqual(list(sw.CHROMIUM_ARGS), seen["args"])
        self.assertTrue(seen["headless"])

    def test_run_step_records_failure_and_notice(self):
        w = sw.Walk(Path("/nonexistent"))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(sw.run_step(w, "a", lambda: {"n": 1}))
            self.assertFalse(sw.run_step(w, "b", lambda: (_ for _ in ()).throw(sw.StepFailed("x", {"d": 1}, notice="人へ"))))
            self.assertFalse(sw.run_step(w, "c", lambda: 1 / 0))
            self.assertFalse(sw.run_step(w, "d", lambda: "not a dict"))
        self.assertEqual([s["ok"] for s in w.steps], [True, False, False, False])
        self.assertEqual(w.steps[1]["detail"], {"d": 1})
        self.assertEqual(w.steps[1]["notice"], "人へ")
        self.assertIn("ZeroDivisionError", w.steps[2]["error"])

    def test_shot_refuses_auth_and_unmasked(self):
        with tempfile.TemporaryDirectory() as t:
            w = sw.Walk(Path(t))
            page = FakePage(None)
            page.url = "http://127.0.0.1:8100/auth/login"
            with self.assertRaises(sw.StepFailed):
                w.shot(page, "login")
            page.url = "http://127.0.0.1:8100/pages/index.html"
            page.unmasked = 1
            with self.assertRaises(sw.StepFailed):
                w.shot(page, "top")
            page.unmasked = 0
            with self.assertRaises(sw.StepFailed):
                w.shot(page, "../x")
            self.assertEqual(w.shot(page, "top"), "01-top.png")


class GateProxyTest(unittest.TestCase):
    """手元の門（GateProxy。組の口への送りも照らす forward proxy）を、手元の試験の組の口で照らす。"""

    def setUp(self):
        self._ups = upstreams()
        self.up, self.other = self._ups.__enter__()
        self.addCleanup(self._ups.__exit__, None, None, None)
        self.origin = f"http://127.0.0.1:{self.up.server_address[1]}"
        self.other_origin = f"http://127.0.0.1:{self.other.server_address[1]}"
        self.held = []

        def verdict(method, url, origins, login_open):
            path = urlsplit(url).path
            if method == "POST" and path == "/auth/login" and login_open:
                return None
            if path.startswith("/private"):
                return "private"
            if path == "/crash":
                raise RuntimeError("boom")
            return None if method in ("GET", "HEAD") or path.startswith("/ok") else "write"
        self.gate = sw.Gate((self.origin,), self.held, verdict)
        self.proxy = sw.GateProxy(self.gate)
        self.addCleanup(self.proxy.close)
        self.auth = proxy_auth(self.proxy)

    def send(self, method, url, **kw):
        return via_proxy(self.proxy.port, method, url, auth=kw.pop("auth", self.auth), **kw)

    def raw(self, data: bytes, until=None, timeout=10) -> bytes:
        """手元の門へ、そのままのバイト列を送り、閉じられるまで（until があれば、それを読むまで）読む。"""
        c = socket.create_connection(("127.0.0.1", self.proxy.port), timeout=timeout)
        try:
            c.sendall(data)
            out = b""
            while until is None or until not in out:
                piece = c.recv(65536)
                if not piece:
                    break
                out += piece
            return out
        finally:
            c.close()

    def test_refuses_without_the_credentials_and_records_nothing(self):
        import base64
        wrong = "Basic " + base64.b64encode(f"{self.proxy.user}:x{self.proxy.password}".encode()).decode()
        for auth in (None, wrong, "Bearer " + self.proxy.password, self.auth.lower(), ""):
            with self.subTest(auth=auth and auth[:6]):
                status, headers, _ = self.send("GET", self.origin + "/x", auth=auth)
                self.assertEqual(status, 407)
                self.assertEqual(headers.get("Proxy-Authenticate"), sw.PROXY_REALM)
                self.assertEqual(headers.get("Connection"), "close")
        two = (f"GET {self.origin}/x HTTP/1.1\r\nHost: a\r\nProxy-Authorization: {self.auth}\r\n"
               f"Proxy-Authorization: {self.auth}\r\n\r\n").encode()
        self.assertTrue(self.raw(two).startswith(b"HTTP/1.1 407 "))       # 資格の見出しが 2 つ
        no_auth_connect = f"CONNECT 127.0.0.1:{self.up.server_address[1]} HTTP/1.1\r\nHost: a\r\n\r\n".encode()
        self.assertTrue(self.raw(no_auth_connect).startswith(b"HTTP/1.1 407 "))
        self.assertEqual(self.up.seen, [])
        self.assertEqual(self.held, [])                                    # 資格の無い送りは記録しない

    def test_passes_group_requests_without_proxy_headers(self):
        status, headers, body = self.send(
            "GET", self.origin + "/page?q=1", headers={"Cookie": "mirumeai_session=tok-1", "Proxy-Connection": "keep-alive",
                                                       "Connection": "X-Hop", "X-Hop": "1", "X-Keep": "2"})
        self.assertEqual((status, body), (200, b"hello:"))
        self.assertEqual(headers.get_all("Set-Cookie"), ["a=1; Path=/", "b=2; Path=/"])
        for hop in ("X-Up-Hop", "Keep-Alive"):                             # 組の口の繋ぎごとの見出しは渡さない
            self.assertIsNone(headers.get(hop))
        seen = self.up.seen[-1]
        self.assertEqual((seen["method"], seen["path"]), ("GET", "/page?q=1"))
        self.assertEqual(seen["headers"]["Host"], f"127.0.0.1:{self.up.server_address[1]}")
        self.assertEqual(seen["headers"]["Cookie"], "mirumeai_session=tok-1")
        self.assertEqual(seen["headers"]["X-Keep"], "2")
        self.assertEqual(seen["headers"]["Connection"], "close")
        names = {k.lower() for k, _ in seen["raw_headers"]}
        self.assertFalse(names & {"proxy-authorization", "proxy-connection", "x-hop", "keep-alive"}, names)
        self.assertNotIn(self.proxy.password, json.dumps(seen["raw_headers"]))
        self.assertEqual(self.held, [])
        # 同じ繋ぎで続けて送れる（ブラウザとの繋ぎは保つ）
        import http.client
        c = http.client.HTTPConnection("127.0.0.1", self.proxy.port, timeout=10)
        try:
            for i in range(3):
                c.request("GET", f"{self.origin}/n{i}", headers={"Proxy-Authorization": self.auth})
                r = c.getresponse()
                self.assertEqual((r.status, r.read()), (200, b"hello:"))
        finally:
            c.close()
        self.assertEqual([x["path"] for x in self.up.seen[-3:]], ["/n0", "/n1", "/n2"])
        # 要求の Host が URL と違っても、組の口へは URL の口の Host を 1 つだけ渡す
        status, _, _ = self.send("GET", self.origin + "/host", headers={"Host": "other.example:1"})
        self.assertEqual(status, 200)
        hosts = [v for k, v in self.up.seen[-1]["raw_headers"] if k.lower() == "host"]
        self.assertEqual(hosts, [f"127.0.0.1:{self.up.server_address[1]}"])

    def test_passes_bodies_by_length_and_chunked(self):
        status, _, body = self.send("POST", self.origin + "/ok/a", body=b"x" * 70000)
        self.assertEqual(status, 200)
        self.assertEqual(self.up.seen[-1]["body"], b"x" * 70000)
        self.assertEqual(body, b"hello:" + b"x" * 70000)
        chunked = (f"POST {self.origin}/ok/b HTTP/1.1\r\nHost: a\r\nProxy-Authorization: {self.auth}\r\n"
                   "Transfer-Encoding: chunked\r\n\r\n3;x=1\r\nabc\r\n2\r\nde\r\n0\r\nX-T: 1\r\n\r\n").encode()
        out = self.raw(chunked, until=b"hello:abcde")
        self.assertTrue(out.startswith(b"HTTP/1.1 200 "), out[:40])
        self.assertEqual(self.up.seen[-1]["body"], b"abcde")
        self.assertEqual(self.up.seen[-1]["headers"].get("Transfer-Encoding"), "chunked")
        self.assertNotIn("X-T", self.up.seen[-1]["headers"])
        # 長さの読み方が 2 つある形・読めない形は送らない
        n = len(self.up.seen)
        for extra in ("Transfer-Encoding: chunked\r\nContent-Length: 3\r\n", "Content-Length: 3\r\nContent-Length: 4\r\n",
                      "Content-Length: -1\r\n", "Transfer-Encoding: gzip, chunked\r\n"):
            with self.subTest(extra=extra):
                out = self.raw((f"POST {self.origin}/ok/c HTTP/1.1\r\nHost: a\r\nProxy-Authorization: {self.auth}\r\n"
                                f"{extra}\r\nabc").encode())
                self.assertTrue(out.startswith(b"HTTP/1.1 400 "), out[:40])
        self.assertEqual(len(self.up.seen), n)

    def test_applies_the_gate_and_records_without_query_or_cookie(self):
        status, _, _ = self.send("POST", self.origin + "/api/save?token=q-Secret-1", body=b"v-Secret-2",
                                 headers={"Cookie": "mirumeai_session=c-Secret-3"})
        self.assertEqual(status, 403)
        status, _, _ = self.send("GET", self.origin + "/private/x?k=q-Secret-1")
        self.assertEqual(status, 403)
        status, _, _ = self.send("GET", self.origin + "/crash")
        self.assertEqual(status, 403)
        self.assertEqual(self.up.seen, [])
        self.assertEqual(self.held, [{"why": "write", "method": "POST", "where": "/api/save", "via": "proxy"},
                                     {"why": "private", "method": "GET", "where": "/private/x", "via": "proxy"},
                                     {"why": "verdict-error", "method": "GET", "where": "/crash", "via": "proxy"}])
        self.assertNotIn("Secret", json.dumps(self.held))
        # 手元の門が断った物は、画面の段の failing_held に依らず通らない扱い
        run = sw.Run(None, None, None, [], None, None, sw.Session(self.origin), self.gate, {}, ())
        self.assertEqual([h["why"] for h in run.failing()], ["write", "private", "verdict-error"])

    def test_closes_the_login_outside_login_and_opens_while_sending(self):
        status, _, _ = self.send("POST", self.origin + "/auth/login", body=b"u=a&p=b")
        self.assertEqual(status, 403)
        self.assertEqual(self.held, [{"why": "login-closed", "method": "POST", "where": "/auth/login", "via": "proxy"}])
        self.gate.login_open = True
        status, _, _ = self.send("POST", self.origin + "/auth/login", body=b"u=a&p=b")
        self.assertEqual(status, 200)
        self.assertEqual([(x["method"], x["path"], x["body"]) for x in self.up.seen], [("POST", "/auth/login", b"u=a&p=b")])

    def test_other_origins_are_outside_even_if_the_gate_lets_them(self):
        port = self.up.server_address[1]
        for url, where in [(self.other_origin + "/leak?k=q-Secret-1", self.other_origin),
                           (f"http://localhost:{port}/x", f"http://localhost:{port}"),
                           (f"http://u-Secret-1@127.0.0.1:{port}/x", f"http://127.0.0.1:{port}"),
                           (f"https://127.0.0.1:{port}/x", f"https://127.0.0.1:{port}"),
                           (f"ftp://127.0.0.1:{port}/x", f"ftp://127.0.0.1:{port}"), ("/x?k=q-Secret-1", "?"),
                           ("http:///x", "?"), (f"http://127.0.0.1:{port}:1/x", "?")]:
            with self.subTest(url=url):
                self.held.clear()
                out = self.raw(f"GET {url} HTTP/1.1\r\nHost: a\r\nProxy-Authorization: {self.auth}\r\n\r\n".encode())
                self.assertTrue(out.startswith(b"HTTP/1.1 403 "), out[:40])
                self.assertEqual(self.held, [{"why": "outside", "method": "GET", "where": where, "via": "proxy"}])
        self.assertNotIn("Secret", json.dumps(self.held))
        # 門の決め方が何でも通しても、組の口のほかへは繋がない（手元の門が自分で照らす）
        self.held.clear()
        self.gate.why = lambda method, url: None
        status, _, _ = self.send("GET", self.other_origin + "/x")
        self.assertEqual(status, 403)
        self.assertEqual([h["why"] for h in self.held], ["outside"])
        self.assertEqual((self.up.seen, self.other.seen), ([], []))

    def test_refuses_and_records_connect(self):
        port = self.up.server_address[1]
        for target, where in [(f"127.0.0.1:{port}", f"127.0.0.1:{port}"), ("[::1]:443", "[::1]:443"),
                              ("u-Secret-1@example.com:443", "example.com:443"), ("[:", "?")]:
            with self.subTest(target=target):
                self.held.clear()
                out = self.raw(f"CONNECT {target} HTTP/1.1\r\nHost: a\r\nProxy-Authorization: {self.auth}\r\n\r\n".encode())
                self.assertTrue(out.startswith(b"HTTP/1.1 403 "), out[:40])
                self.assertEqual(self.held, [{"why": "connect", "method": "CONNECT", "where": where, "via": "proxy"}])
        self.assertEqual(self.up.seen, [])

    def test_does_not_follow_redirects(self):
        status, headers, _ = self.send("GET", self.origin + "/redirect")
        self.assertEqual(status, 302)
        self.assertEqual(headers.get("Location"), self.other_origin + "/leak?k=q-Secret-1")
        self.assertEqual(self.other.seen, [])
        self.assertEqual(self.held, [])

    def test_streams_the_response_as_it_comes(self):
        for path in ("/stream-chunked", "/stream-length", "/stream-close"):
            with self.subTest(path=path):
                self.up.go_on.clear()
                c = socket.create_connection(("127.0.0.1", self.proxy.port), timeout=10)
                try:
                    c.sendall(f"GET {self.origin}{path} HTTP/1.1\r\nHost: a\r\nProxy-Authorization: {self.auth}\r\n\r\n"
                              .encode())
                    got = b""
                    while b"first-piece" not in got:                # 2 つ目を待たせたまま、1 つ目が届く
                        piece = c.recv(65536)
                        self.assertTrue(piece, got)
                        got += piece
                    self.assertNotIn(b"second-piece", got)
                    self.up.go_on.set()
                    while b"second-piece" not in got:
                        piece = c.recv(65536)
                        self.assertTrue(piece, got)
                        got += piece
                finally:
                    c.close()
                head = got.split(b"\r\n\r\n", 1)[0].lower()
                want = {"/stream-chunked": b"transfer-encoding: chunked", "/stream-length": b"content-length: 23",
                        "/stream-close": b"connection: close"}[path]
                self.assertIn(want, head)

    def test_bodiless_replies_and_unreachable_group(self):
        status, headers, body = self.send("HEAD", self.origin + "/page")
        self.assertEqual((status, headers.get("Content-Length"), body), (200, "6", b""))
        status, headers, body = self.send("GET", self.origin + "/empty")
        self.assertEqual((status, body), (204, b""))
        held, gone = unused_port()                                    # 組の口が待ち受けていない
        try:
            gate = sw.Gate((f"http://127.0.0.1:{gone}",), [])
            proxy = sw.GateProxy(gate)
            try:
                status, _, _ = via_proxy(proxy.port, "GET", f"http://127.0.0.1:{gone}/x", auth=proxy_auth(proxy))
            finally:
                proxy.close()
        finally:
            held.close()
        self.assertEqual(status, 502)
        self.assertEqual(gate.held, [])                               # 門は通した（届かなかっただけ）

    def test_close_stops_listening_and_cuts_open_connections(self):
        idle = socket.create_connection(("127.0.0.1", self.proxy.port), timeout=10)   # 続いている繋ぎ（送らずに待つ）
        self.up.go_on.clear()
        streaming = socket.create_connection(("127.0.0.1", self.proxy.port), timeout=10)
        streaming.sendall(f"GET {self.origin}/stream-close HTTP/1.1\r\nHost: a\r\nProxy-Authorization: {self.auth}\r\n\r\n"
                          .encode())
        got = b""
        while b"first-piece" not in got:
            got += streaming.recv(65536)
        # 待ち受けている間は、ほかの処理が同じ口で待ち受けられない
        for opt in ("SO_REUSEADDR", "SO_REUSEPORT"):
            if hasattr(socket, opt):
                probe = socket.socket()
                try:
                    probe.setsockopt(socket.SOL_SOCKET, getattr(socket, opt), 1)
                    with self.assertRaises(OSError):
                        probe.bind(("127.0.0.1", self.proxy.port))
                finally:
                    probe.close()
        t0 = time.monotonic()
        self.proxy.close()
        self.assertLess(time.monotonic() - t0, 4)                     # 続いている繋ぎを切って、待たずに止まる
        try:
            for c in (idle, streaming):
                c.settimeout(5)
                rest = b""
                while True:
                    piece = c.recv(65536)
                    if not piece:
                        break
                    rest += piece
                self.assertNotIn(b"second-piece", rest)
        finally:
            idle.close()
            streaming.close()
        with self.assertRaises(ConnectionRefusedError):
            socket.create_connection(("127.0.0.1", self.proxy.port), timeout=5).close()
        self.assertFalse([t for t in self.proxy._threads if t.is_alive()])
        self.proxy.close()                                            # 2 度呼んでもよい


class RunRecordTest(unittest.TestCase):
    def setUp(self):
        self.gk_port = 18100
        self.c = Case.__new__(Case)
        self.c.gk_port = self.gk_port
        self.c.pids = {"ui": 111, "gdm": 222}
        self.c.serve = None
        self.tmp = tempfile.TemporaryDirectory()
        self.c.work = Path(self.tmp.name) / "work"
        st = self.c.work / "app_run" / "state"
        st.mkdir(parents=True)
        (st / "run_id").write_text(RUN, encoding="utf-8")
        (st / "ui.pid").write_text("111", encoding="utf-8")
        (st / "gdm.pid").write_text("222", encoding="utf-8")
        (self.c.work / "app_run" / "runs").mkdir()
        self.roles = {"ui": "ui_port", "gdm": "gdm_port"}

    def tearDown(self):
        self.tmp.cleanup()

    def read(self, change, alive=lambda pid, rid: True):
        self.c.write_record(change)
        return sw.read_run_record(self.c.work, roles=self.roles, alive=alive)

    def test_reads_group(self):
        rr = self.read({})
        self.assertEqual(rr.origins, {"ui": "http://127.0.0.1:18101", "gdm": "http://127.0.0.1:18100"})
        self.assertEqual(rr.pids, {"ui": 111, "gdm": 222})

    def test_refuses(self):
        bad = [
            ({"result": "stopped"}, "起動した"),
            ({"ended": "x"}, "起動した"),
            ({"dev": False}, "開発の機体のデモ"),
            ({"mode": "plc"}, "開発の機体のデモ"),
            ({"paths": {"work_root": "/elsewhere"}}, "作業ルート"),
            ({"pids": {"ui": 111, "gdm": 999}}, "gdm が動いていません"),
            ({"pids": {"ui": True, "gdm": 222}}, "ui が動いていません"),
            ({"listen": {"host": "192.0.2.1", "ui_port": 1, "gdm_port": 2}}, "この機械の口"),
            ({"listen": {"host": "127.0.0.1", "ui_port": 5, "gdm_port": 5}}, "重なって"),
            ({"listen": {"host": "127.0.0.1", "ui_port": 0, "gdm_port": 5}}, "ui_port"),
        ]
        for change, why in bad:
            with self.subTest(change=change), self.assertRaises(sw.Stop) as cm:
                self.read(change)
            self.assertIn(why, str(cm.exception))
        with self.assertRaises(sw.Stop):
            self.read({}, alive=lambda pid, rid: False)

    def test_refuses_bad_run_id_and_unreadable_record(self):
        (self.c.work / "app_run" / "state" / "run_id").write_text("../x", encoding="utf-8")
        with self.assertRaises(sw.Stop):
            sw.read_run_record(self.c.work, roles=self.roles, alive=lambda pid, rid: True)
        (self.c.work / "app_run" / "state" / "run_id").write_text(RUN, encoding="utf-8")
        (self.c.work / "app_run" / "runs" / f"{RUN}.json").write_text("[" * 100000, encoding="utf-8")
        with self.assertRaises(sw.Stop):
            sw.read_run_record(self.c.work, roles=self.roles, alive=lambda pid, rid: True)


class ServeRecordTest(unittest.TestCase):
    """撮像側の Core の製品の起動の土台の記録（設定の置き場所の親の .state/serve/。形の版 1・2）を読む（#539）。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.roles = {"ui": "ui_port", "gdm": "gdm_port"}

    def tearDown(self):
        self.tmp.cleanup()

    def case(self, version) -> Case:
        c = Case.__new__(Case)
        c.gk_port, c.pids, c.serve = 18100, {"ui": 111, "gdm": 222}, version
        c.case = Path(tempfile.mkdtemp(dir=self.tmp.name)) / "case"
        c.work, c.repo = c.case / "work", c.case / "customer-repo"
        c.config_root, c.home = c.case / "config", c.case / ".state" / "serve"
        c.make_state()
        c.write_record({})
        return c

    def read(self, c, change=None, alive=lambda pid, rid: True, **kw):
        if change is not None:
            c.write_record(change)
        return sw.read_run_record(c.work, roles=self.roles, alive=alive, config_root=kw.get("config_root", c.config_root))

    def test_reads_versions_1_and_2(self):
        for version in (1, 2):
            with self.subTest(version=version):
                c = self.case(version)
                rr = self.read(c)
                self.assertEqual(rr.origins, {"ui": "http://127.0.0.1:18101", "gdm": "http://127.0.0.1:18100"})
                self.assertEqual(rr.pids, {"ui": 111, "gdm": 222})
                self.assertEqual(rr.path, c.home / "runs" / f"{RUN}.json")
                self.assertEqual(rr.config_root, c.config_root)
                self.assertFalse((c.work / "app_run").exists())

    def test_refuses(self):
        for version in (1, 2):
            other = 2 if version == 1 else 1
            c = self.case(version)
            bad = [
                ({"schema_version": 3}, "形の版が違う"),
                ({"schema_version": DROP}, "形の版が違う"),
                ({"schema_version": True}, "形の版が違う"),
                ({"schema_version": str(version)}, "形の版が違う"),
                ({"schema_version": other}, f"形の版 {other}"),     # 版と paths の形が合わない
                ({"run_id": "20261211T000000Z-2"}, "状態の印"),
                ({"mode": "demo"}, "開発の機体の組でない"),
                ({"mode": DROP}, "開発の機体の組でない"),
                ({"usable_as_validation": True}, "開発の機体の組でない"),
                ({"usable_as_validation": DROP}, "開発の機体の組でない"),
                ({"paths": c.serve_paths(config_root=str(c.case / "other"))}, "設定の置き場所"),
                ({"paths": c.serve_paths(serve_home=str(c.case / "other"))}, "設定の置き場所"),
                ({"paths": c.serve_paths(work_root="/elsewhere")}, "作業ルートが違う"),
                ({"paths": DROP}, "設定の置き場所"),
                ({"result": "starting"}, "起動した"),
                ({"ended": {"reason": "signal:SIGTERM"}}, "起動した"),
                ({"pids": {"ui": 111, "gdm": 999}}, "gdm が動いていません"),
                ({"listen": {"host": "192.0.2.1", "ui_port": 1, "gdm_port": 2}}, "この機械の口"),
                ({"listen": {"host": "127.0.0.1", "ui_port": 5, "gdm_port": 5}}, "重なって"),
            ]
            if version == 2:
                bad += [({"paths": c.serve_paths(repo=None)}, "repo の絶対の道が無い"),
                        ({"paths": c.serve_paths(machine="machines/dev.yaml")}, "machine の絶対の道が無い"),
                        ({"paths": c.serve_paths(machine=7)}, "machine の絶対の道が無い")]
            else:
                bad += [({"paths": c.serve_paths(repo=str(c.repo))}, "その版に無い repo"),
                        ({"paths": c.serve_paths(machine=str(c.case / "m.yaml"))}, "その版に無い machine")]
            for change, why in bad:
                with self.subTest(version=version, change=change):
                    with self.assertRaises(sw.Stop) as cm:
                        self.read(c, change)
                    self.assertIn(why, str(cm.exception))
            with self.subTest(version=version, alive=False):
                with self.assertRaises(sw.Stop) as cm:
                    self.read(c, {}, alive=lambda pid, rid: False)
                self.assertIn("動いていません", str(cm.exception))

    def test_refuses_missing_record_and_odd_places(self):
        checks = [
            (lambda c: (c.home / "state" / "gdm.pid").write_text("333", encoding="utf-8"), "gdm が動いていません"),
            (lambda c: (c.home / "state" / "run_id").write_text("../x", encoding="utf-8"), "名前が読めません"),
            (lambda c: (c.home / "runs" / f"{RUN}.json").write_text("[" * 100000, encoding="utf-8"), "読めません"),
            (lambda c: (c.home / "runs" / f"{RUN}.json").unlink(), "読めません"),
            (lambda c: (c.home / "state" / "run_id").unlink(), "組が動いていません"),
        ]
        for spoil, why in checks:
            with self.subTest(why=why):
                c = self.case(2)
                spoil(c)
                with self.assertRaises(sw.Stop) as cm:
                    self.read(c)
                self.assertIn(why, str(cm.exception))
        c = self.case(2)
        for root, why in ((Path("config"), "絶対の道"), (str(c.config_root), "絶対の道"),
                          (c.case / "other" / "config", "組が動いていません")):
            with self.subTest(root=root):
                with self.assertRaises(sw.Stop) as cm:
                    self.read(c, config_root=root)
                self.assertIn(why, str(cm.exception))
        with self.assertRaises(sw.Stop) as cm:          # 設定の置き場所を渡さなければ、前の形の置き場だけを読む
            sw.read_run_record(c.work, roles=self.roles, alive=lambda pid, rid: True)
        self.assertIn("app_run", str(cm.exception))


class SessionTest(unittest.TestCase):
    def setUp(self):
        self.gk = Gatekeeper()

    def tearDown(self):
        self.gk.stop()

    def test_logout_confirmed_and_unconfirmed(self):
        tok = self.gk.try_login(USER, PASSWORD)
        s = sw.Session(self.gk.origin)
        s.attempted, s.token, s.token_known = True, tok, True
        sw.end_session(s)
        self.assertEqual(s.logout, "confirmed")
        self.assertIsNone(s.token)
        self.assertNotIn(tok, self.gk.srv.sessions)
        sw.end_session(s)                                    # 済んでいれば何もしない
        self.assertEqual(self.gk.srv.logouts, 1)

        self.gk.srv.keep_session = True
        tok = self.gk.try_login(USER, PASSWORD)
        s = sw.Session(self.gk.origin)
        s.attempted, s.token, s.token_known = True, tok, True
        sw.end_session(s)
        self.assertTrue(s.logout.startswith("unconfirmed"))
        self.assertNotIn(tok, repr(s))

    def test_logout_does_not_follow_redirect(self):
        for code in (302, 307):
            with self.subTest(code=code), redirecting(code) as (origin, seen):
                s = sw.Session(origin)
                s.attempted, s.token, s.token_known = True, "tok-redirect-1", True
                sw.end_session(s)
                self.assertTrue(s.logout.startswith("unconfirmed"))
                self.assertEqual(seen, [])               # セッションの token を転送の先へ送らない

    def test_not_attempted_and_unknown(self):
        s = sw.Session(self.gk.origin)
        sw.end_session(s)
        self.assertEqual(s.logout, "not_logged_in")
        s = sw.Session(self.gk.origin)
        s.attempted = True
        sw.end_session(s)
        self.assertTrue(s.logout.startswith("unconfirmed"))
        s = sw.Session(self.gk.origin)
        s.attempted, s.token_known = True, True
        sw.end_session(s)
        self.assertEqual(s.logout, "no_session")


class LoginTest(unittest.TestCase):
    def setUp(self):
        self.gk = Gatekeeper()
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name) / "s"
        d.mkdir(mode=0o700)
        os.chmod(d, 0o700)
        self.secret = d / "agent"
        self.secret.write_text(f"{USER}\n{PASSWORD}\n", encoding="utf-8")
        os.chmod(self.secret, 0o600)
        self.mark = Path(self.tmp.name) / "LOGIN_FAILED"

    def tearDown(self):
        self.gk.stop()
        self.tmp.cleanup()

    def login(self, fill_raises=False, after="/pages/index.html", password_type="password", **opts):
        b = FakeBrowser(self.gk, fill_raises=fill_raises, **opts)
        ctx = b.new_context()
        page = ctx.new_page()
        page.after_login = after
        page.pw_type = password_type
        sess = sw.Session(self.gk.origin, self.mark)
        gate = sw.Gate((self.gk.origin,))
        return ctx, page, sess, gate

    def test_logs_in_and_gate_opens_only_while_sending(self):
        ctx, page, sess, gate = self.login()
        self.assertEqual(sw.login(ctx, page, self.gk.origin, self.secret, sess, gate), {"role": sw.ROLE_ADMIN})
        self.assertFalse(gate.login_open)
        self.assertTrue(sess.attempted and sess.token_known and sess.token)
        self.assertFalse(self.mark.exists())
        sw.end_session(sess, ctx)
        self.assertEqual(sess.logout, "confirmed")

    def test_gate_opens_only_while_sending(self):
        ctx, page, sess, _ = self.login()
        held = []
        gate = sw.Gate((self.gk.origin,), held, lambda m, u, o, lo: None if m == "GET" or lo else "write")
        ctx.route("**/*", gate)
        sw.login(ctx, page, self.gk.origin, self.secret, sess, gate)
        self.assertEqual(held, [])
        self.assertEqual(ctx.fake_request("POST", self.gk.origin + "/auth/login"), "abort")
        self.assertEqual([h["why"] for h in held], ["login-closed"])
        sw.end_session(sess, ctx)

    def test_auth_state_reads_directly_with_cookie_and_no_redirect(self):
        for code in (301, 302, 303, 307, 308):
            with self.subTest(code=code), redirecting(code) as (origin, seen):
                ctx = FakeBrowser(self.gk).new_context()
                ctx.token = "tok-1"
                with self.assertRaises(sw.StepFailed):
                    sw.auth_state(ctx, origin)
                self.assertEqual(seen, [])               # 転送の先へは何も送らない（Cookie も）
        for origin in ("https://127.0.0.1:1", "http://example.com:80"):
            with self.subTest(origin=origin), self.assertRaises(sw.StepFailed):   # この機械の http の口でない
                sw.auth_state(FakeBrowser(self.gk).new_context(), origin)
        ctx = FakeBrowser(self.gk).new_context()
        self.assertIsNone(sw.auth_state(ctx, self.gk.origin).get("user"))
        self.assertEqual(ctx.cookie_urls, [self.gk.origin + "/auth/state"])   # 読む道に当たる cookie だけ
        ctx.token = self.gk.try_login(USER, PASSWORD)    # 文脈の cookie を付けて読む
        self.assertEqual(sw.auth_state(ctx, self.gk.origin)["user"]["role"], sw.ROLE_ADMIN)

    def test_refuses_login_page_on_other_origin(self):
        other = "http://127.0.0.1:1"
        ctx, page, sess, gate = self.login()
        page.goto_origin = other                         # ログインの画面への移動が、別の口へ転送された
        with self.assertRaises(sw.StepFailed):
            sw.login(ctx, page, self.gk.origin, self.secret, sess, gate)
        self.assertEqual(page.filled, {})                # 入れない
        self.assertFalse(sess.attempted)
        self.assertEqual(self.gk.srv.login_posts, 0)

    def test_refuses_other_origin_after_sending(self):
        ctx, page, sess, gate = self.login()
        page.after_origin = "http://127.0.0.1:1"
        with self.assertRaises(sw.StepFailed):
            sw.login(ctx, page, self.gk.origin, self.secret, sess, gate)
        self.assertTrue(sess.attempted)
        self.assertTrue(self.mark.exists())              # 送った後なので、失敗の印を残す
        sw.end_session(sess, ctx)
        self.assertEqual(sess.logout, "confirmed")

    def test_refuses_odd_gatekeeper_state(self):
        self.gk.srv.odd_state = True
        ctx, page, sess, gate = self.login()
        with self.assertRaises(sw.StepFailed):
            sw.login(ctx, page, self.gk.origin, self.secret, sess, gate)
        self.assertFalse(sess.attempted)
        self.assertEqual(page.filled, {})

    def test_wrong_secret_leaves_mark(self):
        self.secret.write_text(f"{USER}\nwrong-{PASSWORD}\n", encoding="utf-8")
        ctx, page, sess, gate = self.login()
        with self.assertRaises(sw.StepFailed):
            sw.login(ctx, page, self.gk.origin, self.secret, sess, gate)
        self.assertTrue(self.mark.exists())
        self.assertNotIn(PASSWORD, self.mark.read_text(encoding="utf-8"))
        self.assertEqual(page.filled["#p"], "")                       # 合言葉の欄を空にした

    def test_mark_left_on_any_stop_after_sending(self):
        for wrong in (True, False):
            with self.subTest(wrong=wrong):
                if self.mark.exists():
                    self.mark.unlink()
                pw = f"wrong-{PASSWORD}" if wrong else PASSWORD
                self.secret.write_text(f"{USER}\n{pw}\n", encoding="utf-8")
                ctx, page, sess, gate = self.login(interrupt_click=True)
                with self.assertRaises(sw.Interrupted):
                    sw.login(ctx, page, self.gk.origin, self.secret, sess, gate)
                self.assertTrue(self.mark.exists())
                self.assertFalse(gate.login_open)
                sw.end_session(sess, ctx)
                self.assertEqual(self.gk.srv.sessions, set())

    def test_unmasked_field_is_not_filled(self):
        ctx, page, sess, gate = self.login(password_type="text")
        with self.assertRaises(sw.StepFailed):
            sw.login(ctx, page, self.gk.origin, self.secret, sess, gate)
        self.assertEqual(page.filled, {})
        self.assertFalse(sess.attempted)
        self.assertFalse(self.mark.exists())

    def test_playwright_error_text_is_not_passed_on(self):
        ctx, page, sess, gate = self.login(fill_raises=True)
        with self.assertRaises(sw.StepFailed) as cm:
            sw.login(ctx, page, self.gk.origin, self.secret, sess, gate)
        self.assertNotIn(USER, str(cm.exception))
        self.assertNotIn(PASSWORD, str(cm.exception))
        self.assertIsNone(cm.exception.__cause__)
        self.assertTrue(cm.exception.__suppress_context__)

    def test_refuses_non_admin_and_password_change(self):
        for setup, after in [(lambda s: setattr(s, "role", "OPERATOR"), "/pages/index.html"),
                             (lambda s: setattr(s, "must_change", True), "/pages/index.html"),
                             (lambda s: None, "/auth/password")]:
            with self.subTest(after=after):
                self.gk.srv.role, self.gk.srv.must_change = sw.ROLE_ADMIN, False
                if self.mark.exists():
                    self.mark.unlink()
                setup(self.gk.srv)
                ctx, page, sess, gate = self.login(after=after)
                with self.assertRaises(sw.StepFailed):
                    sw.login(ctx, page, self.gk.origin, self.secret, sess, gate)
                self.assertTrue(self.mark.exists())
                sw.end_session(sess, ctx)
                self.assertEqual(sess.logout, "confirmed")

    def test_login_only_once_per_session(self):
        ctx, page, sess, gate = self.login()
        sw.login(ctx, page, self.gk.origin, self.secret, sess, gate)
        ctx2, page2, _, _ = self.login()
        with self.assertRaises(sw.StepFailed) as cm:
            sw.login(ctx2, page2, self.gk.origin, self.secret, sess, gate)
        self.assertIn("2 度目", str(cm.exception))
        self.assertEqual(self.gk.srv.login_posts, 1)
        self.assertEqual(page2.filled, {})
        sw.end_session(sess, ctx)
        self.assertEqual(self.gk.srv.sessions, set())

    def test_login_not_sent_while_marked(self):
        self.mark.write_text("x", encoding="utf-8")
        ctx, page, sess, gate = self.login()
        with self.assertRaises(sw.StepFailed) as cm:
            sw.login(ctx, page, self.gk.origin, self.secret, sess, gate)
        self.assertIn("印", str(cm.exception))
        self.assertEqual(self.gk.srv.login_posts, 0)
        self.assertEqual(page.filled, {})

    def test_login_not_sent_after_session_ended(self):
        ctx, page, sess, gate = self.login()
        sw.end_session(sess, ctx)
        with self.assertRaises(sw.StepFailed):
            sw.login(ctx, page, self.gk.origin, self.secret, sess, gate)
        self.assertEqual(self.gk.srv.login_posts, 0)
        self.assertEqual(page.filled, {})

    def test_refuses_before_sending_when_license_unusable(self):
        self.gk.srv.usable = False
        ctx, page, sess, gate = self.login()
        with self.assertRaises(sw.StepFailed):
            sw.login(ctx, page, self.gk.origin, self.secret, sess, gate)
        self.assertFalse(sess.attempted)
        self.assertEqual(page.filled, {})


class MainTest(unittest.TestCase):
    def setUp(self):
        self.gk = Gatekeeper()
        Case.gk_port = self.gk.port
        Case.pids = {"ui": MARKED["ui"], "gdm": MARKED["gdm"]}
        self.cases = []

    def tearDown(self):
        for c in self.cases:
            c.close()
        self.gk.stop()

    def case(self, cfg=None) -> Case:
        c = Case(self.gk, cfg)
        self.cases.append(c)
        return c

    def assert_no_secret(self, c, *texts):
        for t in (*texts, c.all_text()):
            self.assertNotIn(PASSWORD, t)
            self.assertNotIn(USER, t)

    def test_passes_logs_out_and_keeps_no_secret(self):
        c = self.case()
        code, out, err, browser = run_main(c, self.gk, env={"DEBUG": "pw:api", "NODE_OPTIONS": "--inspect"})
        self.assertEqual(code, 0, out + err)
        rec = c.walk_json()
        self.assertEqual(rec["result"], "passed")
        self.assertEqual(rec["logout"], "confirmed")
        self.assertEqual([s["step"] for s in rec["steps"]], ["login", "look"])   # extra は all に入らない
        self.assertLessEqual(set(rec["steps"][1]["env"]),
                             {"HOME", "LANG", "LC_ALL", "PATH", "PLAYWRIGHT_BROWSERS_PATH", "TMPDIR"})
        self.assertIn("PLAYWRIGHT_BROWSERS_PATH", rec["steps"][1]["env"])
        self.assertEqual(rec["steps"][1]["masks"], [sw.USER_BADGE])
        self.assertEqual(rec["product"], "p1")
        self.assertEqual(rec["group"], {"commit": "abc"})
        self.assertEqual(rec["steps_file"], "dev/screen_steps.py")
        self.assertEqual(self.gk.srv.sessions, set())
        self.assertTrue(all(ctx.closed and ctx.token is None for ctx in browser.contexts))
        self.assertEqual(browser.contexts[0].kw.get("accept_downloads"), False)
        walk_json = sorted((c.work / "app_run" / "screen_walk").glob("*/walk.json"))[-1]
        self.assertEqual(stat.S_IMODE(os.stat(walk_json).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(walk_json.parent).st_mode), 0o700)
        self.assertEqual(os.environ.get("DEBUG"), None)                         # 環境を戻した
        self.assertEqual(list((c.case / ".cache" / "screen-walk").iterdir()), [])  # 一時の置き場を消した
        self.assert_no_secret(c, out, err)
        px = browser.contexts[0].kw["proxy"]
        self.assertEqual(px["bypass"], "<-loopback>")                            # 組の口への送りも手元の門を通す
        for shown in (px["username"], px["password"]):
            self.assertNotIn(shown, c.all_text() + out + err)

    def test_import_refused_during_walk_fails(self):
        """流れの間の読み込みも照らし、止めたら段が誤りを受け止めても通らない扱いにする（ログアウトはする）。"""
        saved = (list(sys.path), list(sys.meta_path), sw.CaseImports.current)
        module = "sw_walk_part_" + os.urandom(6).hex()

        def restore():
            sys.path[:], sys.meta_path[:], sw.CaseImports.current = saved
            sys.modules.pop(module, None)
        self.addCleanup(restore)
        for mode, want in ((0o644, 0), (0o666, 1)):
            with self.subTest(mode=oct(mode)):
                sys.modules.pop(module, None)
                c = self.case()
                lib = c.case / "lib"
                lib.mkdir()
                os.chmod(lib, 0o755)
                mark = c.case / "PART-LOADED"
                (lib / f"{module}.py").write_text(marking(mark), encoding="utf-8")
                os.chmod(lib / f"{module}.py", mode)
                (c.repo / "dev" / "steps.json").write_text(json.dumps({"look": "import", "lib": str(lib),
                                                                       "module": module}), encoding="utf-8")
                code, out, err, _ = run_main(c, self.gk)
                self.assertEqual(code, want, out + err)
                rec = c.walk_json()
                self.assertEqual(rec["logout"], "confirmed")
                self.assertEqual(mark.exists(), want == 0)
                self.assertEqual(bool(rec["refused_imports"]), want == 1)
                self.assertEqual("読み込みを止めました" in err, want == 1)
                if want == 0:
                    self.assertIsInstance(sys.modules[module].__spec__.loader, sw._CheckedLoader)
        with self.subTest("in-hook-before-start"):            # 始める前の hook で止めたら、始めない
            sys.modules.pop(module, None)
            c = self.case()
            lib = c.case / "lib"
            lib.mkdir()
            os.chmod(lib, 0o755)
            mark = c.case / "PART-LOADED"
            (lib / f"{module}.py").write_text(marking(mark), encoding="utf-8")
            os.chmod(lib / f"{module}.py", 0o666)
            (c.repo / "dev" / "steps.json").write_text(json.dumps({"import_in": "find_group", "lib": str(lib),
                                                                   "module": module}), encoding="utf-8")
            code, out, err, browser = run_main(c, self.gk)
            self.assertEqual(code, 2, out + err)
            self.assertIn("読み込むファイル", err)
            self.assertFalse(mark.exists())
            self.assertEqual(browser.contexts, [])
            self.assertFalse((c.work / "app_run" / "screen_walk").exists())

    def test_step_failure_and_notice(self):
        c = self.case({"look": "fail", "notice": "人に知らせる文"})
        code, out, err, _ = run_main(c, self.gk)
        self.assertEqual(code, 1)
        self.assertEqual(err.count("人に知らせる文"), 1)
        self.assertEqual(c.walk_json()["logout"], "confirmed")
        self.assert_no_secret(c, out, err)

    def test_write_request_and_dialog_fail(self):
        for mode in ("write", "dialog"):
            with self.subTest(mode=mode):
                c = self.case({"look": mode})
                code, out, err, _ = run_main(c, self.gk)
                self.assertEqual(code, 1, out + err)
                self.assert_no_secret(c, out, err)

    def test_websocket_is_refused_and_fails(self):
        c = self.case({"look": "websocket"})
        code, out, err, browser = run_main(c, self.gk)
        self.assertEqual(code, 1, out + err)
        ws = browser.contexts[0].ws_opened[0]
        self.assertFalse(ws.closed)                      # 呼ばない（本物の同期の API では戻らない）
        self.assertFalse(ws.connected)
        held = c.walk_json()["held"]
        self.assertEqual(held, [{"why": "websocket", "method": "WEBSOCKET", "where": "/ws/live"}])
        self.assertNotIn("q-Secret-1", c.all_text())
        self.assertEqual(c.walk_json()["logout"], "confirmed")

    def test_blocked_api_use_fails(self):
        c = self.case({"look": "blocked"})
        code, out, err, _ = run_main(c, self.gk)
        self.assertEqual(code, 1, out + err)
        self.assertEqual(c.walk_json()["held"], [{"why": "blocked-api", "method": "API", "where": "WebSocketStream"}])
        self.assertEqual(c.walk_json()["logout"], "confirmed")

    def test_leaving_sends_refused_are_recorded_once_and_fail(self):
        c = self.case({"look": "leaving"})
        code, out, err, _ = run_main(c, self.gk)
        self.assertEqual(code, 1, out + err)
        self.assertEqual(c.walk_json()["held"], [{"why": "blocked-api", "method": "API", "where": "sendBeacon"},
                                                 {"why": "blocked-api", "method": "API", "where": "keepalive"}])
        self.assertEqual(c.walk_json()["logout"], "confirmed")

    def test_network_stop_fails_and_keeps_no_secret(self):
        c = self.case({"look": "outside"})
        code, out, err, browser = run_main(c, self.gk)
        self.assertEqual(code, 1, out + err)
        held = c.walk_json()["held"]
        self.assertEqual(held, [{"why": "outside", "method": "GET", "where": "http://127.0.0.1:1"}])
        self.assertNotIn("Secret-1", c.all_text() + out + err)
        self.assertEqual(c.walk_json()["logout"], "confirmed")
        port = int(browser.contexts[0].kw["proxy"]["server"].rsplit(":", 1)[1])
        probe = socket.socket()
        try:
            probe.bind(("127.0.0.1", port))              # 流れの後に、手元の門を止めて口を返している
        finally:
            probe.close()

    def test_proxy_passes_group_reads_and_its_refusal_fails(self):
        c = self.case({"look": "proxy_read"})
        code, out, err, browser = run_main(c, self.gk)
        self.assertEqual(code, 0, out + err)
        rec = c.walk_json()
        self.assertEqual(rec["steps"][1]["proxy_status"], 200)       # 手元の門を通って組の口へ届いた
        self.assertEqual(rec["held"], [])
        px = browser.contexts[0].kw["proxy"]
        for shown in (px["username"], px["password"]):              # 手元の門の資格は、出力と記録に出さない
            self.assertNotIn(shown, c.all_text() + out + err)
        with self.assertRaises(ConnectionRefusedError):             # 流れの後に、手元の門を止めている
            socket.create_connection(("127.0.0.1", int(px["server"].rsplit(":", 1)[1])), timeout=5).close()
        c = self.case({"look": "proxy_write"})
        code, out, err, browser = run_main(c, self.gk)
        self.assertEqual(code, 1, out + err)
        rec = c.walk_json()
        self.assertEqual(rec["steps"][1]["proxy_status"], 403)
        self.assertEqual(rec["held"], [{"why": "write", "method": "POST", "where": "/api/save", "via": "proxy"}])
        self.assertEqual(rec["logout"], "confirmed")
        self.assertNotIn("q-Secret-1", c.all_text() + out + err)

    def test_playwright_without_websocket_gate_stops_before_login(self):
        c = self.case()
        code, out, err, browser = run_main(c, self.gk, no_ws=True)
        self.assertEqual(code, 1, out + err)
        self.assertEqual(self.gk.srv.login_posts, 0)     # ログインを送らない
        self.assertTrue(all(x.closed for x in browser.contexts))
        self.assertEqual(c.walk_json()["crashed"], "StepFailed")
        self.assert_no_secret(c, out, err)

    def test_other_origin_is_held_but_not_failing(self):
        c = self.case({"look": "other"})
        code, out, err, _ = run_main(c, self.gk)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(c.walk_json()["held"][0]["why"], "other-origin")

    def test_interrupt_and_crash_still_log_out(self):
        for mode in ("interrupt", "crash"):
            with self.subTest(mode=mode):
                c = self.case({"look": mode})
                code, out, err, _ = run_main(c, self.gk)
                self.assertEqual(code, 1)
                self.assertEqual(c.walk_json()["logout"], "confirmed")
                self.assertEqual(self.gk.srv.sessions, set())
                self.assert_no_secret(c, out, err)

    def test_logout_unconfirmed_is_3(self):
        self.gk.srv.keep_session = True
        c = self.case()
        code, out, err, _ = run_main(c, self.gk)
        self.assertEqual(code, 3)
        self.assertIn("ログアウトを確かめられません", err)
        self.assertTrue((c.case / ".cache" / "screen-walk" / sw.LOGIN_FAILED).exists())   # 人が確かめるまで流さない
        self.assert_no_secret(c, out, err)
        code, out, err, browser = run_main(c, self.gk)
        self.assertEqual(code, 2)
        self.assertEqual(browser.contexts, [])

    def test_session_is_read_only_from_login_context(self):
        for order in ("login_first", "other_first", "login_open"):
            with self.subTest(order=order):
                c = self.case({"split_close": order})
                code, out, err, browser = run_main(c, self.gk, wait_fails=True)
                self.assertEqual(code, 1, out + err)
                self.assertEqual(c.walk_json()["logout"], "confirmed")
                self.assertEqual(self.gk.srv.sessions, set())
                self.assertTrue((c.case / ".cache" / "screen-walk" / sw.LOGIN_FAILED).exists())
                self.assertIsNone(browser.contexts[0].token)            # ログインした文脈の cookie も消す

    def test_login_send_outside_login_fails(self):
        c = self.case({"verdict": "open", "look": "login_post"})
        code, out, err, _ = run_main(c, self.gk)
        self.assertEqual(code, 1, out + err)
        self.assertEqual([h["why"] for h in c.walk_json()["held"]], ["login-closed"])
        self.assertEqual(self.gk.srv.login_posts, 1)

    def test_record_and_notice_survive_odd_values(self):
        for look, why in (("odd_name", None), ("broken_steps", "流れの結果を照らせません"),
                          ("prewrite", "walk.json）を書けません")):
            for keep in (False, True):
                with self.subTest(look=look, keep=keep):
                    self.gk.srv.keep_session = keep
                    c = self.case({"look": look})
                    code, out, err, _ = run_main(c, self.gk)
                    self.assertEqual(code, 3 if keep else 1, out + err)
                    if why:
                        self.assertIn(why, err)
                    if keep:
                        self.assertIn("ログアウトを確かめられません", err)
                    if look == "odd_name":
                        rec = c.walk_json()
                        self.assertEqual(rec["changes"]["work_root"]["added"], 1)
                        if not keep:
                            self.assertEqual(rec["logout"], "confirmed")
                    self.assert_no_secret(c, out, err)
        self.gk.srv.keep_session = False

    def test_checked_group_does_not_follow_later_changes(self):
        c = self.case({"preflight": "widen_kept", "look": "other"})
        code, out, err, _ = run_main(c, self.gk)
        self.assertEqual(code, 0, out + err)
        rec = c.walk_json()
        self.assertEqual(len(rec["origins"]), 2)
        self.assertEqual(rec["group"], {"commit": "abc"})
        self.assertEqual([h["why"] for h in rec["held"]], ["other-origin"])

    def test_place_check_error_after_run_fails(self):
        c = self.case({"look": "odd_place"})
        code, out, err, _ = run_main(c, self.gk)
        self.assertEqual(code, 1, out + err)
        self.assertEqual(c.walk_json()["changes"], {"error": "TypeError"})

    def test_finish_message_fails(self):
        c = self.case({"finish": "検査を終えられませんでした"})
        code, out, err, _ = run_main(c, self.gk)
        self.assertEqual(code, 1)
        self.assertIn("検査を終えられませんでした", err)

    def test_changed_place_fails(self):
        c = self.case({"look": "touch"})
        code, out, err, _ = run_main(c, self.gk)
        self.assertEqual(code, 1)
        self.assertEqual(c.walk_json()["changes"]["work_root"]["paths"], ["data.txt"])

    def test_wrong_login_leaves_mark_and_next_run_stops(self):
        c = self.case()
        c.secret.write_text(f"{USER}\nwrong-{PASSWORD}\n", encoding="utf-8")
        code, out, err, _ = run_main(c, self.gk)
        self.assertEqual(code, 1)
        mark = c.case / ".cache" / "screen-walk" / sw.LOGIN_FAILED
        self.assertTrue(mark.exists())
        self.assert_no_secret(c, out, err)
        code, out, err, browser = run_main(c, self.gk)
        self.assertEqual(code, 2)
        self.assertIn("前にログインが通りませんでした", err)
        self.assertEqual(browser.contexts, [])

    def test_playwright_error_with_secret_is_not_shown(self):
        c = self.case()
        code, out, err, _ = run_main(c, self.gk, fill_raises=True)
        self.assertEqual(code, 1)
        self.assert_no_secret(c, out, err)

    def test_stops_before_start(self):
        c = self.case()
        checks = [
            (lambda: c.argv()[:1] + ["relative/steps.py"] + c.argv()[2:], "絶対の道"),
            (lambda: c.argv("--steps", "nope"), "--steps"),
            (lambda: c.argv()[:-2] + ["--product=-x"], "--product"),
        ]
        for make, why in checks:
            with self.subTest(why=why):
                browser = FakeBrowser(self.gk)
                err = io.StringIO()
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                    code = sw.main(make(), launch=lambda pw: contextlib.nullcontext(browser))
                self.assertEqual(code, 2)
                self.assertIn(why, err.getvalue())

    def test_stops_on_open_secret_without_reading(self):
        c = self.case()
        os.chmod(c.secret, 0o644)
        code, out, err, browser = run_main(c, self.gk)
        self.assertEqual(code, 2)
        self.assertIn("本人だけ", err)
        self.assertEqual(browser.contexts, [])
        self.assert_no_secret(c, out, err)

    def test_stops_outside_case_and_on_bad_record(self):
        c = self.case()
        with tempfile.TemporaryDirectory() as t:
            code, out, err, _ = run_main(c, self.gk, "--work-root", t)
        self.assertEqual(code, 2)
        self.assertIn("案件のフォルダ", err)
        c.write_record({"dev": False})
        code, out, err, _ = run_main(c, self.gk)
        self.assertEqual(code, 2)
        self.assertIn("開発の機体のデモ", err)

    def test_help_shows_case_description_and_args(self):
        c = self.case()
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as cm:
            sw.main(["--case-steps", str(c.steps), "--help"])
        self.assertEqual(cm.exception.code, 0)
        for want in ("試験の画面の段", "--product", "--work-root", "--secret", "look,extra"):
            self.assertIn(want, out.getvalue())
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as cm:
            sw.main(["--help"])
        self.assertEqual(cm.exception.code, 0)
        self.assertIn("--case-steps", out.getvalue())

    def test_tool_checks_group_itself(self):
        c0 = self.case()
        good = {"ui": f"http://127.0.0.1:{c0.ui_port()}", "gdm": self.gk.origin}
        record = str(c0.work / "app_run" / "runs" / f"{RUN}.json")
        bad = [
            ({"origins": {"ui": good["ui"], "gdm": "http://192.0.2.1:8100"}, "login": "http://192.0.2.1:8100"},
             {}, "この機械の http の口"),
            ({"origins": {"ui": good["ui"], "gdm": "https://127.0.0.1:8100"}, "login": "https://127.0.0.1:8100"},
             {}, "この機械の http の口"),
            ({"origins": good, "login": "http://127.0.0.1:9"}, {}, "ログインする口"),
            ({"origins": {"ui": good["ui"], "gdm": "http://127.0.0.1:9"}, "login": "http://127.0.0.1:9"},
             {}, "待ち受けの番号"),
            ({"origins": good, "login": good["gdm"], "record": record + ".old"}, {}, "今の起動の記録"),
            ({"origins": good, "login": good["gdm"], "run_id": "20261211T000000Z-2"}, {}, "今の起動の記録"),
            ({"origins": good, "login": good["gdm"]}, {"dev": False}, "開発の機体のデモ"),
            ({"origins": good, "login": good["gdm"]}, {"mode": "plc"}, "開発の機体のデモ"),
            ({"origins": good, "login": good["gdm"]}, {"ended": "x"}, "起動した"),
            ({"origins": good, "login": good["gdm"]}, {"result": "stopped"}, "起動した"),
            ({"origins": good, "login": good["gdm"]}, {"paths": {"work_root": "/elsewhere"}}, "作業ルートが違う"),
            ({"origins": good, "login": good["gdm"]},
             {"listen": {"host": "192.0.2.1", "ui_port": c0.ui_port(), "gdm_port": self.gk.port}}, "待ち受けがこの機械"),
            ({"origins": list(good.values()), "login": good["gdm"]}, {}, "find_group が組"),
            ({"origins": good, "login": good["gdm"], "info": [1]}, {}, "find_group が組"),
            ({"origins": good, "login": good["gdm"], "record": "none"}, {}, "find_group が組"),
            ({"origins": good, "login": good["gdm"], "raw_config_root": str(c0.case)}, {}, "find_group が組"),
            ({"origins": good, "login": good["gdm"]}, {"pids": {}}, "pids"),
            ({"origins": good, "login": good["gdm"]}, {"pids": {"../x": MARKED["ui"]}}, "役の名前"),
            ({"origins": good, "login": good["gdm"]}, {"pids": {"ui": MARKED["ui"], "gdm": 999999}},
             "gdm が動いていません"),
            ({"origins": good, "login": good["gdm"]}, {"pids": {"ui": MARKED["ui"], "gdm": MARKED["ui"]}},
             "gdm が動いていません"),
        ]
        for cfg, rec_change, why in bad:
            with self.subTest(why=why, cfg=cfg):
                c = self.case({"find_group": "manual", **cfg})
                c.write_record(rec_change)
                code, out, err, browser = run_main(c, self.gk)
                self.assertEqual(code, 2, out + err)
                self.assertIn(why, err)
                self.assertEqual(browser.contexts, [])
        c = self.case({"find_group": "manual", "origins": good, "login": good["gdm"]})
        code, out, err, _ = run_main(c, self.gk)
        self.assertEqual(code, 0, out + err)

    def test_tool_checks_run_id_form_itself(self):
        c0 = self.case()
        good = {"ui": f"http://127.0.0.1:{c0.ui_port()}", "gdm": self.gk.origin}
        c = self.case({"find_group": "manual", "origins": good, "login": good["gdm"]})
        runs = c.work / "app_run" / "runs"
        (runs / "odd-id.json").write_text((runs / f"{RUN}.json").read_text(encoding="utf-8"), encoding="utf-8")
        (c.work / "app_run" / "state" / "run_id").write_text("odd-id\n", encoding="utf-8")
        code, out, err, browser = run_main(c, self.gk)
        self.assertEqual(code, 2, out + err)
        self.assertIn("今の起動の記録の組でない", err)
        self.assertEqual(browser.contexts, [])

    def test_tool_checks_group_processes_itself(self):
        c = self.case()                         # 画面の段の read_run_record は組の印を照らさない形
        (c.work / "app_run" / "state" / "gdm.pid").write_text(f"{MARKED['plain']}\n", encoding="utf-8")
        c.write_record({"pids": {"ui": MARKED["ui"], "gdm": MARKED["plain"]}})
        code, out, err, browser = run_main(c, self.gk)
        self.assertEqual(code, 2, out + err)
        self.assertIn("gdm が動いていません", err)
        self.assertEqual(browser.contexts, [])

    # ---- 撮像側の Core の製品の起動の土台の組（#539）

    def serve_case(self, version, cfg=None) -> Case:
        c = Case(self.gk, cfg, serve=version)
        self.cases.append(c)
        return c

    def test_serve_group_passes(self):
        for version in (1, 2):
            with self.subTest(version=version):
                c = self.serve_case(version)
                code, out, err, browser = run_main(c, self.gk)
                self.assertEqual(code, 0, out + err)
                rec = c.walk_json()
                self.assertEqual(rec["result"], "passed")
                self.assertEqual(rec["logout"], "confirmed")
                self.assertEqual(rec["run_record"], str(c.home / "runs" / f"{RUN}.json"))
                self.assertEqual(rec["origins"], [f"http://127.0.0.1:{c.ui_port()}", self.gk.origin])
                self.assertFalse((c.work / "app_run" / "state").exists())   # 前の形の記録は無くてよい
                self.assert_no_secret(c, out, err)

    def test_tool_checks_serve_group_itself(self):
        def paths(**change):
            return lambda c: {"paths": c.serve_paths(**change)}

        for version in (1, 2):
            other = 2 if version == 1 else 1
            c0 = self.serve_case(version)
            good = {"ui": f"http://127.0.0.1:{c0.ui_port()}", "gdm": self.gk.origin}
            bad = [
                ({}, {"schema_version": 3}, "形の版が違う"),
                ({}, {"schema_version": DROP}, "形の版が違う"),
                ({}, {"schema_version": other}, f"形の版 {other}"),
                ({}, {"run_id": "20261211T000000Z-2"}, "状態の印"),
                ({}, {"mode": "demo"}, "開発の機体の組でない"),
                ({}, {"usable_as_validation": True}, "開発の機体の組でない"),
                ({}, {"ended": {"reason": "signal:SIGTERM"}}, "起動した"),
                ({}, {"result": "failed"}, "起動した"),
                ({}, paths(work_root="/elsewhere"), "作業ルートが違う"),
                ({}, paths(config_root="/elsewhere/config"), "設定の置き場所"),
                ({}, paths(serve_home="/elsewhere/.state/serve"), "設定の置き場所"),
                ({}, {"listen": {"host": "127.0.0.1", "ui_port": c0.ui_port(), "gdm_port": 9}}, "待ち受けの番号"),
                ({}, {"listen": {"host": "192.0.2.1", "ui_port": c0.ui_port(), "gdm_port": self.gk.port}},
                 "待ち受けがこの機械"),
                ({}, {"pids": {"ui": MARKED["ui"], "gdm": MARKED["plain"]}}, "gdm が動いていません"),
                ({}, {"pids": {"ui": MARKED["ui"], "gdm": MARKED["ui"]}}, "gdm が動いていません"),   # PID の印と違う
                ({}, {"pids": {}}, "pids"),
                ({"run_id": "20261211T000000Z-2"}, {}, "今の起動の記録の組でない"),
                (lambda c: {"record": str(c.home / "runs" / "other.json")}, {}, "今の起動の記録でない"),
                ({"given_config_root": None}, {}, "今の起動の記録でない"),
                (lambda c: {"given_config_root": str(c.case / "other" / "config")}, {}, "今の起動の記録でない"),
                ({"given_config_root": "config"}, {}, "find_group が組"),
                (lambda c: {"given_config_root": str(c.case),       # serve の置き場が案件のフォルダの外
                            "record": str(c.case.parent / ".state" / "serve" / "runs" / f"{RUN}.json")},
                 {}, "serve の置き場"),
            ]
            if version == 2:
                bad += [({}, paths(machine=None), "machine の絶対の道が無い")]
            else:
                bad += [({}, paths(repo="/elsewhere/repo"), "その版に無い repo")]
            for cfg, rec_change, why in bad:
                with self.subTest(version=version, why=why, cfg=cfg):
                    c = self.serve_case(version, {"find_group": "manual_serve", "origins": good, "login": good["gdm"]})
                    if callable(cfg):
                        (c.repo / "dev" / "steps.json").write_text(json.dumps(
                            {**json.loads((c.repo / "dev" / "steps.json").read_text(encoding="utf-8")), **cfg(c)}),
                            encoding="utf-8")
                    elif cfg:
                        (c.repo / "dev" / "steps.json").write_text(json.dumps(
                            {**json.loads((c.repo / "dev" / "steps.json").read_text(encoding="utf-8")), **cfg}),
                            encoding="utf-8")
                    c.write_record(rec_change(c) if callable(rec_change) else rec_change)
                    code, out, err, browser = run_main(c, self.gk)
                    self.assertEqual(code, 2, out + err)
                    self.assertIn(why, err)
                    self.assertEqual(browser.contexts, [])
            c = self.serve_case(version, {"find_group": "manual_serve", "origins": good, "login": good["gdm"]})
            code, out, err, _ = run_main(c, self.gk)
            self.assertEqual(code, 0, out + err)

    def test_tool_checks_serve_record_is_there(self):
        c0 = self.serve_case(2)
        good = {"ui": f"http://127.0.0.1:{c0.ui_port()}", "gdm": self.gk.origin}
        cfg = {"find_group": "manual_serve", "origins": good, "login": good["gdm"], "run_id": RUN}
        for name, why in (("state/run_id", "組が動いていません"), (f"runs/{RUN}.json", "起動の記録を読めません"),
                          ("state/gdm.pid", "gdm の PID の印")):
            with self.subTest(name=name):
                c = self.serve_case(2, cfg)
                (c.home / name).unlink()
                code, out, err, browser = run_main(c, self.gk)
                self.assertEqual(code, 2, out + err)
                self.assertIn(why, err)
                self.assertEqual(browser.contexts, [])

    def test_tool_checks_serve_group_processes_itself(self):
        c = self.serve_case(2)                  # 画面の段の read_run_record は組の印を照らさない形
        (c.home / "state" / "gdm.pid").write_text(f"{MARKED['plain']}\n", encoding="utf-8")
        c.write_record({"pids": {"ui": MARKED["ui"], "gdm": MARKED["plain"]}})
        code, out, err, browser = run_main(c, self.gk)
        self.assertEqual(code, 2, out + err)
        self.assertIn("gdm が動いていません", err)
        self.assertEqual(browser.contexts, [])

    def test_serve_config_root_must_be_inside_case(self):
        with tempfile.TemporaryDirectory() as t:     # 設定の置き場所がリンクで外を指す（serve の置き場は中）
            c = self.serve_case(2)
            (c.case / "config").rmdir()
            (c.case / "config").symlink_to(t, target_is_directory=True)
            code, out, err, browser = run_main(c, self.gk)
        self.assertEqual(code, 2, out + err)
        self.assertIn("設定の置き場所", err)
        self.assertIn("案件のフォルダ", err)
        self.assertEqual(browser.contexts, [])

    def test_checked_group_is_fixed(self):
        c = self.case({"preflight": "widen"})
        code, out, err, browser = run_main(c, self.gk)
        self.assertEqual(code, 2, out + err)
        self.assertIn("preflight", err)
        self.assertEqual(browser.contexts, [])

    def test_login_only_once_in_a_flow(self):
        for cfg, wrong, posts in [({"relogin": "new"}, False, 1), ({"relogin": "new"}, True, 1),
                                  ({"relogin": "same"}, False, 1), ({"relogin": "same", "first_unmasked": True}, False, 0)]:
            with self.subTest(cfg=cfg, wrong=wrong):
                self.gk.srv.login_posts = 0
                c = self.case(cfg)
                if wrong:
                    c.secret.write_text(f"{USER}\nwrong-{PASSWORD}\n", encoding="utf-8")
                code, out, err, browser = run_main(c, self.gk)
                self.assertEqual(code, 1, out + err)
                rec = c.walk_json()
                again = [s for s in rec["steps"] if s["step"] == "again"]
                self.assertEqual(len(again), 1)
                self.assertFalse(again[0]["ok"])
                self.assertEqual(self.gk.srv.login_posts, posts)
                self.assertEqual(self.gk.srv.sessions, set())
                self.assertIn(rec["logout"], ("confirmed", "no_session", "not_logged_in"))
                self.assertEqual([p.filled for ctx in browser.contexts for p in ctx.pages][-1], {})
                self.assert_no_secret(c, out, err)

    def test_flow_without_login_still_checks_secret_file(self):
        c = self.case({"needs_login": False, "call_login": False})
        os.chmod(c.secret, 0o644)
        code, out, err, browser = run_main(c, self.gk)
        self.assertEqual(code, 2)
        self.assertIn("本人だけ", err)
        self.assertEqual(browser.contexts, [])

    def test_verdict_error_alone_fails(self):
        c = self.case({"verdict": "crash_probe", "look": "probe"})
        code, out, err, _ = run_main(c, self.gk)
        self.assertEqual(code, 1, out + err)
        rec = c.walk_json()
        self.assertTrue(all(s["ok"] for s in rec["steps"]))
        self.assertEqual([h["why"] for h in rec["held"]], ["verdict-error"])

    def test_more_hook_errors_stop_before_start(self):
        for key in ("add_arguments", "check_args", "needs_login", "watched"):
            with self.subTest(hook=key):
                c = self.case({key: "crash"})
                code, out, err, browser = run_main(c, self.gk)
                self.assertEqual(code, 2, out + err)
                self.assertIn(f"{key} で止まりました", err)
                self.assertEqual(browser.contexts, [])
                self.assertFalse((c.work / "app_run" / "screen_walk").exists())

    def test_hook_values_must_be_dicts(self):
        for key in ("watched", "record_fields"):
            with self.subTest(hook=key):
                c = self.case({key: "list"})
                code, out, err, browser = run_main(c, self.gk)
                self.assertEqual(code, 2, out + err)
                self.assertIn("辞書を返しません", err)
                self.assertEqual(browser.contexts, [])

    def test_odd_watched_place_stops(self):
        c = self.case({"watched": "odd"})
        code, out, err, browser = run_main(c, self.gk)
        self.assertEqual(code, 2, out + err)
        self.assertIn("照らす置き場", err)
        self.assertEqual(browser.contexts, [])

    def test_record_keeps_odd_values_and_logout_notice(self):
        c = self.case({"record_fields": "odd_values"})
        code, out, err, _ = run_main(c, self.gk)
        self.assertEqual(code, 0, out + err)
        rec = c.walk_json()
        self.assertEqual(rec["where"], "/x/y")
        self.assertEqual(rec["('t', 1)"], "tuple-key")
        c = self.case({"record_fields": "unwritable"})
        code, out, err, _ = run_main(c, self.gk)
        self.assertEqual(code, 1, out + err)
        self.assertIn("記録の値を書けません", err)
        rec = c.walk_json()
        self.assertEqual((rec["result"], rec["logout"]), ("failed", "confirmed"))
        self.gk.srv.keep_session = True
        for mode in ("odd_values", "unwritable"):
            with self.subTest(mode=mode):
                c = self.case({"record_fields": mode})
                code, out, err, _ = run_main(c, self.gk)
                self.assertEqual(code, 3, out + err)
                self.assertIn("ログアウトを確かめられません", err)
                self.assertEqual(c.walk_json()["result"], "logout_unconfirmed")
                self.assert_no_secret(c, out, err)

    def test_empty_case_steps_stops_with_message(self):
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            code = sw.main(["--case-steps", "", "--work-root", "/x", "--secret", "/y"])
        self.assertEqual(code, 2)
        self.assertIn("--case-steps", err.getvalue())

    def test_secret_must_be_inside_case_in_every_flow(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t) / "s"
            d.mkdir(mode=0o700)
            os.chmod(d, 0o700)
            f = d / "agent"
            f.write_text(f"{USER}\n{PASSWORD}\n", encoding="utf-8")
            os.chmod(f, 0o600)
            for needs in (True, False):
                with self.subTest(needs_login=needs):
                    c = self.case({"needs_login": needs, "call_login": False})
                    code, out, err, browser = run_main(c, self.gk, "--secret", str(f))
                    self.assertEqual(code, 2)
                    self.assertIn("合言葉のファイル", err)
                    self.assertEqual(browser.contexts, [])

    def test_flow_without_login_refuses_login(self):
        c = self.case({"needs_login": False})
        code, out, err, browser = run_main(c, self.gk)
        self.assertEqual(code, 1)
        rec = c.walk_json()
        self.assertIn("ログインしない形", rec["steps"][0]["error"])
        self.assertEqual(browser.contexts[0].pages[0].filled, {})
        self.assertEqual(self.gk.srv.sessions, set())
        self.assert_no_secret(c, out, err)
        c = self.case({"needs_login": False, "call_login": False})
        (c.case / ".cache" / "screen-walk").mkdir()
        (c.case / ".cache" / "screen-walk" / sw.LOGIN_FAILED).write_text("x", encoding="utf-8")
        code, out, err, _ = run_main(c, self.gk)
        self.assertEqual(code, 0, out + err)
        self.assertEqual([s["step"] for s in c.walk_json()["steps"]], ["look"])

    def test_preflight_hook(self):
        for mode, why in (("stop", "始める前の案件の照らしで止めた"), ("crash", "preflight で止まりました")):
            with self.subTest(mode=mode):
                c = self.case({"preflight": mode})
                code, out, err, browser = run_main(c, self.gk)
                self.assertEqual(code, 2)
                self.assertIn(why, err)
                self.assertEqual(browser.contexts, [])

    def test_hook_errors_stop_before_start_and_leave_nothing(self):
        for cfg, why in (({"find_group": "crash"}, "find_group"), ({"record_fields": "crash"}, "record_fields")):
            with self.subTest(why=why):
                c = self.case(cfg)
                code, out, err, _ = run_main(c, self.gk)
                self.assertEqual(code, 2, out + err)
                self.assertIn(why, err)
                self.assertFalse((c.case / ".cache" / "screen-walk").exists())
                self.assertFalse((c.work / "app_run" / "screen_walk").exists())

    def test_config_root_must_be_inside_case(self):
        with tempfile.TemporaryDirectory() as t:
            c = self.case({"config_root": t})
            code, out, err, _ = run_main(c, self.gk)
        self.assertEqual(code, 2)
        self.assertIn("設定の置き場所", err)
        c = self.case()
        (c.case / "config").mkdir()
        (c.repo / "dev" / "steps.json").write_text(json.dumps({"config_root": str(c.case / "config")}), encoding="utf-8")
        code, out, err, _ = run_main(c, self.gk)
        self.assertEqual(code, 0, out + err)

    def test_signal_still_logs_out(self):
        def mine(signum, frame):   # 流す前の受け手（試験の順によらず、戻ることを照らす）
            pass

        saved = {s: signal.signal(s, mine) for s in sw.HANDLED}
        try:
            c = self.case({"look": "signal"})
            code, out, err, _ = run_main(c, self.gk)
            self.assertEqual(code, 1)
            rec = c.walk_json()
            self.assertEqual(rec["interrupted"], "SIGTERM")
            self.assertEqual(rec["signals"], ["SIGTERM"])
            self.assertEqual(rec["logout"], "confirmed")
            self.assertEqual(self.gk.srv.sessions, set())
            for s in sw.HANDLED:
                self.assertIs(signal.getsignal(s), mine, s)
        finally:
            for s, h in saved.items():
                signal.signal(s, h)

    def test_refused_dialog_stops_next_step(self):
        c = self.case({"look": "dialog"})
        code, out, err, _ = run_main(c, self.gk, "--steps", "look,extra")
        self.assertEqual(code, 1)
        self.assertEqual([s["step"] for s in c.walk_json()["steps"]], ["login", "look"])

    def test_verdict_error_fails(self):
        c = self.case({"verdict": "crash"})
        code, out, err, _ = run_main(c, self.gk)
        self.assertEqual(code, 1)
        self.assertIn("verdict-error", [h["why"] for h in c.walk_json()["held"]])

    def test_cache_link_stops(self):
        c = self.case()
        real = c.case / "real-cache"
        (c.case / ".cache").rename(real)
        (c.case / ".cache").symlink_to(real)
        code, out, err, _ = run_main(c, self.gk)
        self.assertEqual(code, 2)
        self.assertIn("リンク", err)

    def test_refuses_this_repository_and_odd_steps_files(self):
        here = Path(__file__).resolve()
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = sw.main(["--case-steps", str(here), "--work-root", "/x", "--secret", "/y"])
        self.assertEqual(code, 2)
        self.assertIn("顧客 Repository", err.getvalue())
        c = self.case()
        os.chmod(c.steps, 0o666)
        code, out, err, _ = run_main(c, self.gk)
        self.assertEqual(code, 2)
        self.assertIn("others）が書ける", err)
        os.chmod(c.steps, 0o644)
        os.chmod(c.steps.parent, 0o757)
        code, out, err, _ = run_main(c, self.gk)
        self.assertEqual(code, 2)
        self.assertIn("置き場（親の dir）", err)
        os.chmod(c.steps.parent, 0o755)
        c.steps.write_text("def case_tool(sw):\n    return 1\n", encoding="utf-8")
        code, out, err, _ = run_main(c, self.gk)
        self.assertEqual(code, 2)
        self.assertIn("CaseTool", err)


# ------------------------------------------------------------------ 画面の段のファイルの書き手の照らし

ME = os.geteuid()
OTHER = ME + 1000
UNDEF = 0xFFFFFFFF
A_USER_OBJ, A_USER, A_GROUP_OBJ, A_GROUP, A_MASK, A_OTHER = 0x01, 0x02, 0x04, 0x08, 0x10, 0x20


def mini_steps(mark, step="look"):
    """読み込まれたら印（mark）を残す、小さな画面の段のファイルの中身。"""
    return (f"from pathlib import Path\n"
            f"Path({str(mark)!r}).write_text('loaded', encoding='utf-8')\n"
            f"def case_tool(sw):\n"
            f"    return sw.CaseTool(description='t', steps=({step!r},), find_group=lambda w: None,\n"
            f"                       walk=lambda run: None)\n")


def acl_bytes(*entries, version=2):
    """拡張属性の中身（版と、(種類, 権限, 番号) の並び。本物と同じく種類と番号の順に並べる）。"""
    ordered = sorted(entries, key=lambda e: (e[0], e[2]))
    return struct.pack("<I", version) + b"".join(struct.pack("<HHI", t, p, i) for t, p, i in ordered)


#: 持ち主 rw・群 r・others r だけの形
ACL_BASE = ((A_USER_OBJ, 6, UNDEF), (A_GROUP_OBJ, 4, UNDEF), (A_OTHER, 4, UNDEF))


def user(name, uid, gid):
    return SimpleNamespace(pw_name=name, pw_uid=uid, pw_gid=gid)


def eio(_fd):
    raise OSError(errno.EIO, os.strerror(errno.EIO))


def inode(target):
    """道か開いた fd の (dev, ino)。"""
    st = os.fstat(target) if isinstance(target, int) else os.stat(target)
    return st.st_dev, st.st_ino


def as_owner(target, uid, gid=None):
    """target（道）を開いた fd の stat だけ、持ち主を uid に（gid を渡せば群も）見せる fstat。"""
    key = inode(target)

    def fstat(fd):
        st = os.fstat(fd)
        if (st.st_dev, st.st_ino) != key:
            return st
        return os.stat_result((st.st_mode, st.st_ino, st.st_dev, st.st_nlink, uid, st.st_gid if gid is None else gid,
                               st.st_size, int(st.st_atime), int(st.st_mtime), int(st.st_ctime)))
    return fstat


def eio_at(target):
    """target（道）を開いた fd の stat だけ読めない fstat。"""
    key = inode(target)

    def fstat(fd):
        st = os.fstat(fd)
        if (st.st_dev, st.st_ino) == key:
            raise OSError(errno.EIO, os.strerror(errno.EIO))
        return st
    return fstat


class FakeAccounts:
    """群の名簿・利用者の一覧・拡張属性を差し替えた読み手（本物の群と ACL を試験の中で作らずに照らす）。

    拡張属性の読み手は、開いた fd だけを受ける（道を渡すと落ちる）。中身は道の (dev, ino) で引く。
    """

    def __init__(self, gid, *, primary=None, members=(), others=(), groups=None, acls=None, listed=(),
                 xattr_error=None, get_error=None, list_error=None, only=None, no_xattr=False, fstat=None):
        self.groups = {gid: SimpleNamespace(gr_mem=list(members))} if groups is None else groups
        self.users = [user("me-q", ME, gid if primary is None else primary), *others]
        self.acls = {(inode(p), n): v for (p, n), v in (acls or {}).items()}   # (道, 名前) -> 中身
        self.listed = list(listed)            # 拡張属性の一覧に足す名前
        self.xattr_error = xattr_error        # 拡張属性を読むときの誤り（一覧と中身）
        self.get_error = get_error            # 拡張属性の中身を読むときだけの誤り
        self.list_error = list_error          # 拡張属性の一覧を読むときだけの誤り
        self.only = None if only is None else inode(only)   # listed と誤りを効かせる道（None はどの道にも）
        self.no_xattr = no_xattr
        self.fstat = fstat

    def _here(self, key):
        return self.only is None or key == self.only

    def _pwnam(self, name):
        for u in self.users:
            if u.pw_name == name:
                return u
        raise KeyError(name)

    def _pwuid(self, uid):
        for u in self.users:
            if u.pw_uid == uid:
                return u
        raise KeyError(uid)

    @staticmethod
    def _fd(fd):
        if not isinstance(fd, int):
            raise TypeError(f"開いた fd でない: {fd!r}")
        return inode(fd)

    def _getxattr(self, fd, name):
        key = self._fd(fd)
        err = self.xattr_error if self.xattr_error is not None else self.get_error
        if err is not None and self._here(key):
            raise OSError(err, os.strerror(err))
        if (key, name) not in self.acls:
            raise OSError(errno.ENODATA, os.strerror(errno.ENODATA))
        return self.acls[(key, name)]

    def _listxattr(self, fd):
        key = self._fd(fd)
        err = self.xattr_error if self.xattr_error is not None else self.list_error
        if err is not None and self._here(key):
            raise OSError(err, os.strerror(err))
        return [n for (k, n) in self.acls if k == key] + (self.listed if self._here(key) else [])

    def lookup(self):
        return sw.Lookup(fstat=self.fstat or os.fstat,
                         getgrgid=lambda g: self.groups[g], getpwnam=self._pwnam, getpwuid=self._pwuid,
                         getpwall=lambda: list(self.users),
                         getxattr=None if self.no_xattr else self._getxattr,
                         listxattr=None if self.no_xattr else self._listxattr)


class CaseFileWritersTest(unittest.TestCase):
    """画面の段のファイルとその置き場（親の dir）に本人のほかの人が書き込める形があれば、読み込む前に止める。

    通るときは、照らした中身をそのまま流す。段のファイルは読み込まれたら印を残す形にし、止めたときに読み込んで
    いないことも照らす。
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.mark = root / "LOADED"
        self.other_mark = root / "OTHER-LOADED"
        self.repo = root / "case" / "customer-repo"
        (self.repo / ".git").mkdir(parents=True)
        self.dir = self.repo / "dev"
        self.dir.mkdir()
        for d in (self.repo.parent, self.repo, self.dir):   # 流す人の umask と群に依らないように
            os.chmod(d, 0o755)
        self.f = self.dir / "screen_steps.py"
        self.f.write_text(mini_steps(self.mark), encoding="utf-8")
        os.chmod(self.f, 0o644)
        self.gid = os.stat(self.f).st_gid
        self.dgid = os.stat(self.dir).st_gid

    def tearDown(self):
        self.tmp.cleanup()

    def modes(self, fmode=0o644, dmode=0o755):
        os.chmod(self.f, fmode)
        os.chmod(self.dir, dmode)

    def stops(self, look, place, path=None):
        self.mark.unlink(missing_ok=True)
        with self.assertRaises(sw.Stop) as cm:
            sw.load_case(str(path or self.f), look=look)
        msg = str(cm.exception)
        if place == "dir":
            self.assertIn("置き場（親の dir）", msg)
        elif place == "upper":
            self.assertIn("上の置き場", msg)
        else:
            self.assertNotIn("置き場", msg)
        self.assertFalse(self.mark.exists(), "止める前に段のファイルを読み込んだ")
        return msg

    def passes(self, look, path=None):
        tool, repo, case, rel = sw.load_case(str(path or self.f), look=look)
        self.assertEqual((tool.steps, repo, rel), (("look",), self.repo, "dev/screen_steps.py"))
        self.assertTrue(self.mark.exists())
        self.assertFalse(self.other_mark.exists())
        self.mark.unlink()

    def test_only_self_can_write_passes(self):
        f, d = self.f, self.dir
        own = acl_bytes((A_USER_OBJ, 6, UNDEF), (A_USER, 6, ME), (A_GROUP_OBJ, 6, UNDEF), (A_MASK, 6, UNDEF),
                        (A_OTHER, 4, UNDEF))
        cases = {
            "plain": (0o644, 0o755, {}),
            "group-self": (0o664, 0o2775, {}),
            "acl-self": (0o664, 0o2775, {"acls": {(f, sw.ACL_ACCESS): own, (d, sw.ACL_ACCESS): own,
                                                  (d, sw.ACL_DEFAULT): own}}),
            "other-attr": (0o644, 0o755, {"listed": ["security.selinux", "user.note"]}),
        }
        for name, (fm, dm, kw) in cases.items():
            with self.subTest(name):
                self.modes(fm, dm)
                self.assertEqual(self.gid, self.dgid)
                self.passes(FakeAccounts(self.gid, **kw).lookup())
        with self.subTest("real-readers"):
            self.modes()
            self.passes(None)

    def test_stops_when_someone_else_can_write(self):
        f = self.f
        g, og = self.gid, self.gid + 7
        other = user("other-q", OTHER, og)
        cases = {
            "others-bit": (0o646, {}),
            "group-member": (0o664, {"members": ["other-q"], "others": [other]}),
            "group-primary-user": (0o664, {"others": [user("other-q", OTHER, g)]}),
            "group-not-primary": (0o664, {"primary": og}),
            "group-unknown": (0o664, {"groups": {}}),
            "group-member-unknown": (0o664, {"members": ["ghost-q"]}),
            "acl-user": (0o644, {"acls": {(f, sw.ACL_ACCESS): acl_bytes(*ACL_BASE, (A_USER, 6, OTHER),
                                                                         (A_MASK, 4, UNDEF))}}),
            "acl-group": (0o644, {"others": [other], "groups": {g: SimpleNamespace(gr_mem=[]),
                                                                og: SimpleNamespace(gr_mem=[])},
                                  "acls": {(f, sw.ACL_ACCESS): acl_bytes(*ACL_BASE, (A_GROUP, 6, og),
                                                                         (A_MASK, 6, UNDEF))}}),
            "acl-group-obj": (0o644, {"members": ["other-q"], "others": [other],
                                      "acls": {(f, sw.ACL_ACCESS): acl_bytes((A_USER_OBJ, 6, UNDEF),
                                                                             (A_GROUP_OBJ, 6, UNDEF),
                                                                             (A_MASK, 4, UNDEF),
                                                                             (A_OTHER, 4, UNDEF))}}),
            "acl-other": (0o644, {"acls": {(f, sw.ACL_ACCESS): acl_bytes((A_USER_OBJ, 6, UNDEF),
                                                                          (A_GROUP_OBJ, 4, UNDEF),
                                                                          (A_OTHER, 6, UNDEF))}}),
            "acl-version": (0o644, {"acls": {(f, sw.ACL_ACCESS): acl_bytes(*ACL_BASE, version=1)}}),
            "acl-length": (0o644, {"acls": {(f, sw.ACL_ACCESS): acl_bytes(*ACL_BASE) + b"\0"}}),
            "acl-empty": (0o644, {"acls": {(f, sw.ACL_ACCESS): acl_bytes()}}),
            "acl-tag": (0o644, {"acls": {(f, sw.ACL_ACCESS): acl_bytes(*ACL_BASE, (0x40, 4, UNDEF))}}),
            "acl-denied": (0o644, {"xattr_error": errno.EACCES, "only": f}),
            "acl-unsupported": (0o644, {"xattr_error": errno.EOPNOTSUPP, "only": f}),
            "acl-content-denied": (0o644, {"get_error": errno.EACCES, "only": f}),
            "acl-content-unsupported": (0o644, {"get_error": errno.EOPNOTSUPP, "only": f}),
            "acl-list-denied": (0o644, {"list_error": errno.EACCES, "only": f}),
            "acl-other-kind": (0o644, {"listed": ["system.nfs4_acl"], "only": f}),
        }
        for name, (fm, kw) in cases.items():
            with self.subTest(name):
                self.modes(fm)
                self.stops(FakeAccounts(g, **kw).lookup(), "file")

    def test_parent_dir_stops_when_someone_else_can_write(self):
        d = self.dir
        g = self.dgid
        named = acl_bytes(*ACL_BASE, (A_USER, 7, OTHER), (A_MASK, 5, UNDEF))
        cases = {
            "others-bit": (0o757, {}),
            "group-member": (0o2775, {"members": ["other-q"], "others": [user("other-q", OTHER, g + 7)]}),
            "group-primary-user": (0o775, {"others": [user("other-q", OTHER, g)]}),
            "acl-access": (0o755, {"acls": {(d, sw.ACL_ACCESS): named}}),
            "acl-default": (0o755, {"acls": {(d, sw.ACL_DEFAULT): named}}),
            "acl-denied": (0o755, {"xattr_error": errno.EACCES, "only": d}),
            "acl-unsupported": (0o755, {"xattr_error": errno.EOPNOTSUPP, "only": d}),
            "acl-content-unsupported": (0o755, {"get_error": errno.EOPNOTSUPP, "only": d}),
            "acl-list-denied": (0o755, {"list_error": errno.EACCES, "only": d}),
            "acl-other-kind": (0o755, {"listed": ["system.richacl"], "only": d}),
            "acl-no-reader": (0o755, {"no_xattr": True}),       # 読み手が無ければ、先に照らす置き場で止まる
            "sticky-others": (0o1777, {}),                       # 置き場は sticky でも、ほかの人が書ければ止める
            "stat-unreadable": (0o755, {"fstat": eio}),
        }
        for name, (dm, kw) in cases.items():
            with self.subTest(name):
                self.modes(0o644, dm)
                self.stops(FakeAccounts(g, **kw).lookup(), "dir")
        with self.subTest("through-link"):           # 道の先の本物の置き場を見る
            self.modes()
            shared = self.repo / "shared"
            shared.mkdir()
            (shared / "screen_steps.py").write_text(mini_steps(self.mark), encoding="utf-8")
            os.chmod(shared / "screen_steps.py", 0o644)
            os.chmod(shared, 0o757)
            (self.repo / "link").symlink_to(shared)
            self.stops(FakeAccounts(g).lookup(), "dir", self.repo / "link" / "screen_steps.py")

    def test_owner_must_be_self(self):
        for path, kind in ((self.f, stat.S_IFREG | 0o644), (self.dir, stat.S_IFDIR | 0o755)):
            fd = os.open(path, os.O_RDONLY)
            try:
                for uid, bad in ((OTHER, True), (ME, False)):
                    with self.subTest(path=path.name, uid=uid):
                        st = os.stat_result((kind, 1, 1, 1, uid, self.gid, 0, 0, 0, 0))
                        look = FakeAccounts(self.gid, fstat=lambda _fd, st=st: st).lookup()
                        self.assertEqual(sw.writable_by_others(fd, look) is not None, bad)
            finally:
                os.close(fd)

    def test_runs_the_checked_source_not_other_forms(self):
        """置き場に段のファイルと別の中身の形があっても、照らした段のファイルの中身をそのまま流す。"""
        import importlib.util
        import py_compile
        src = Path(self.tmp.name) / "other_steps.py"
        src.write_text(mini_steps(self.other_mark, "other"), encoding="utf-8")
        cfile = importlib.util.cache_from_source(str(self.f))
        py_compile.compile(str(src), cfile=cfile, doraise=True,
                           invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
        spec = importlib.util.spec_from_file_location("probe_steps", self.f)    # 前提: 置いた形が効く
        spec.loader.exec_module(importlib.util.module_from_spec(spec))
        self.assertTrue(self.other_mark.exists())
        self.other_mark.unlink()
        self.mark.unlink(missing_ok=True)
        self.passes(FakeAccounts(self.gid).lookup())
        self.passes(None)

    def test_runs_what_was_checked_when_swapped_after_check(self):
        """照らした後に道の先が入れ替わっても、照らした物の中身を流す（道で読み直さない）。"""
        swap = self.dir / "swap.py"
        swap.write_text(mini_steps(self.other_mark, "other"), encoding="utf-8")
        os.chmod(swap, 0o644)
        done = []

        def fstat(fd):
            st = os.fstat(fd)
            if stat.S_ISREG(st.st_mode) and not done:
                os.replace(swap, self.f)
                done.append(fd)
            return st

        self.passes(FakeAccounts(self.gid, fstat=fstat).lookup())
        self.assertEqual(len(done), 1)

    def test_stops_when_replaced_during_check(self):
        """照らしの間に段のファイルがリンクや普通でないファイルに替わったら、辿らず・読まずに止める。"""
        target = Path(self.tmp.name) / "elsewhere.py"
        target.write_text(mini_steps(self.other_mark, "other"), encoding="utf-8")
        os.chmod(target, 0o644)
        kinds = {"link": (lambda: self.f.symlink_to(target), "リンク"),
                 "fifo": (lambda: os.mkfifo(self.f, 0o644), "普通の .py のファイルでない")}
        for name, (make, word) in kinds.items():
            with self.subTest(name):
                self.f.unlink(missing_ok=True)
                self.f.write_text(mini_steps(self.mark), encoding="utf-8")
                done = []

                def fstat(fd, make=make, done=done):
                    st = os.fstat(fd)
                    if stat.S_ISDIR(st.st_mode) and not done:
                        self.f.unlink()
                        make()
                        done.append(fd)
                    return st

                self.assertIn(word, self.stops(FakeAccounts(self.gid, fstat=fstat).lookup(), "file"))
                self.assertEqual(len(done), 1)
                self.assertFalse(self.other_mark.exists())

    def test_real_acl_stops(self):
        """本物の ACL（置ける所だけ）でも、本人のほかの人への書き込みを見て止める。"""
        named = acl_bytes(*ACL_BASE, (A_USER, 6, OTHER), (A_MASK, 4, UNDEF))
        try:
            os.setxattr(str(self.f), sw.ACL_ACCESS, named)
        except (OSError, AttributeError) as e:
            self.skipTest(f"ACL を置けない: {e}")
        self.assertEqual(stat.S_IMODE(os.stat(self.f).st_mode), 0o644)
        msg = self.stops(None, "file")
        self.assertIn("ACL", msg)
        os.removexattr(str(self.f), sw.ACL_ACCESS)
        self.passes(None)
        dflt = acl_bytes((A_USER_OBJ, 7, UNDEF), (A_USER, 7, OTHER), (A_GROUP_OBJ, 5, UNDEF), (A_MASK, 5, UNDEF),
                         (A_OTHER, 5, UNDEF))
        try:
            os.setxattr(str(self.dir), sw.ACL_DEFAULT, dflt)
        except OSError as e:
            self.skipTest(f"dir に ACL を置けない: {e}")
        msg = self.stops(None, "dir")
        self.assertIn("ACL", msg)

    def test_upper_dir_stops_when_someone_else_can_write(self):
        """置き場より上の dir に本人のほかの人が書き込める形（名前を替えられる形）があれば、読み込む前に止める。"""
        up, g = self.repo, self.gid
        named = acl_bytes(*ACL_BASE, (A_USER, 7, OTHER), (A_MASK, 5, UNDEF))
        cases = {
            "others-bit": (0o757, {}),
            "group-member": (0o2775, {"members": ["other-q"], "others": [user("other-q", OTHER, g + 7)]}),
            "group-not-primary": (0o775, {"primary": g + 7}),
            "acl-access": (0o755, {"acls": {(up, sw.ACL_ACCESS): named}}),
            "acl-default": (0o755, {"acls": {(up, sw.ACL_DEFAULT): named}}),
            "acl-denied": (0o755, {"xattr_error": errno.EACCES, "only": up}),
            "acl-other-kind": (0o755, {"listed": ["system.nfs4_acl"], "only": up}),
            "acl-list-denied": (0o755, {"list_error": errno.EACCES, "only": up}),
            "stat-unreadable": (0o755, {"fstat": eio_at(up)}),
            "owner-other": (0o755, {"fstat": as_owner(up, OTHER)}),
            "root-others-bit": (0o757, {"fstat": as_owner(up, 0)}),
            "sticky-owner-other": (0o1777, {"fstat": as_owner(up, OTHER)}),
        }
        for name, (mode, kw) in cases.items():
            with self.subTest(name):
                os.chmod(up, mode)
                msg = self.stops(FakeAccounts(g, **kw).lookup(), "upper")
                self.assertIn(str(up), msg)
        with self.subTest("real-readers"):
            os.chmod(up, 0o757)
            self.assertIn(str(up), self.stops(None, "upper"))
        with self.subTest("upper-of-upper"):
            os.chmod(up, 0o755)
            os.chmod(up.parent, 0o757)
            self.assertIn(str(up.parent), self.stops(FakeAccounts(g).lookup(), "upper"))
        os.chmod(up.parent, 0o755)

    def test_upper_dir_passes_for_self_root_and_sticky(self):
        """上の dir は、本人か root の物で本人のほかの人が書き込めなければ通す。sticky の dir は書き込める人を見ない。"""
        up = self.repo
        cases = {
            "group-self": (0o2775, {}),
            "root": (0o755, {"fstat": as_owner(up, 0)}),
            "sticky": (0o1777, {}),
            "sticky-root": (0o1777, {"fstat": as_owner(up, 0)}),
        }
        for name, (mode, kw) in cases.items():
            with self.subTest(name):
                os.chmod(up, mode)
                self.passes(FakeAccounts(self.gid, **kw).lookup())
        with self.subTest("real-readers-sticky"):
            os.chmod(up, 0o1777)
            self.passes(None)
        os.chmod(up, 0o755)

    def test_links_on_the_way_are_resolved_and_their_dirs_checked(self):
        """道の途中のリンクは、リンクを置いた dir（本物の道の外でも）と、先の本物の道の dir を全部照らす。"""
        hold = Path(self.tmp.name) / "hold"
        hold.mkdir()
        os.chmod(hold, 0o755)
        (hold / "abs").symlink_to(self.dir)
        (hold / "rel").symlink_to(Path("..") / "case" / "customer-repo" / "dev")
        for name in ("abs", "rel"):
            with self.subTest(name):
                self.passes(FakeAccounts(self.gid).lookup(), hold / name / "screen_steps.py")
        with self.subTest("holder-writable"):
            os.chmod(hold, 0o757)
            self.assertIn(str(hold), self.stops(FakeAccounts(self.gid).lookup(), "upper", hold / "abs" / "screen_steps.py"))
            os.chmod(hold, 0o755)
        with self.subTest("real-upper-writable"):
            os.chmod(self.repo, 0o757)
            self.assertIn(str(self.repo),
                          self.stops(FakeAccounts(self.gid).lookup(), "upper", hold / "abs" / "screen_steps.py"))
            os.chmod(self.repo, 0o755)
        with self.subTest("sticky-holder"):
            os.chmod(hold, 0o1755)
            self.assertIn("リンクを辿りません", self.stops(FakeAccounts(self.gid).lookup(), "link",
                                                    hold / "abs" / "screen_steps.py"))
            os.chmod(hold, 0o755)
        with self.subTest("too-many-links"):
            (hold / "loop").symlink_to("loop")
            real_readlink, calls = os.readlink, []

            def readlink(*a, **kw):                # 上限が効かないときに、止まらずに回り続けないように
                calls.append(1)
                if len(calls) > 10 * sw.MAX_LINKS:
                    raise AssertionError("リンクを辿り続けた")
                return real_readlink(*a, **kw)
            with mock.patch.object(sw.os, "readlink", readlink), self.assertRaises(sw.Stop) as cm:
                sw._open_chain(str(hold / "loop"))
            self.assertIn("リンクを辿りません", str(cm.exception))
            self.assertEqual(len(calls), sw.MAX_LINKS)

    def test_runs_what_was_checked_when_upper_swapped_after_check(self):
        """照らした後に上の dir が入れ替わっても、照らした物の中身を流す（道で開き直さない）。"""
        other = Path(self.tmp.name) / "other-repo"
        (other / ".git").mkdir(parents=True)
        (other / "dev").mkdir()
        (other / "dev" / "screen_steps.py").write_text(mini_steps(self.other_mark), encoding="utf-8")
        for d in (other, other / "dev"):
            os.chmod(d, 0o755)
        os.chmod(other / "dev" / "screen_steps.py", 0o644)
        done = []

        def fstat(fd):
            st = os.fstat(fd)
            if stat.S_ISREG(st.st_mode) and not done:
                os.rename(self.repo, self.repo.parent / "old-repo")
                os.rename(other, self.repo)
                done.append(fd)
            return st

        self.passes(FakeAccounts(self.gid, fstat=fstat).lookup())
        self.assertEqual(len(done), 1)


def importing_steps(mark, lib, module, *, catch=False):
    """読み込みの道に lib を足して module を読み込み、読み込まれたら印（mark）を残す画面の段のファイルの中身。"""
    imp = f"try:\n    import {module}\nexcept ImportError:\n    pass\n" if catch else f"import {module}\n"
    return (f"import sys\nfrom pathlib import Path\n"
            f"sys.path.insert(0, {str(lib)!r})\n"
            f"{imp}"
            f"Path({str(mark)!r}).write_text('loaded', encoding='utf-8')\n"
            f"def case_tool(sw):\n"
            f"    return sw.CaseTool(description='t', steps=('look',), find_group=lambda w: None,\n"
            f"                       walk=lambda run: None)\n")


def marking(mark):
    """読み込まれたら印（mark）を残すモジュールの中身。"""
    return f"from pathlib import Path\nPath({str(mark)!r}).write_text('loaded', encoding='utf-8')\nVALUE = 1\n"


class CaseImportsTest(unittest.TestCase):
    """画面の段のファイルが読み込む物（import）は、読み込みの道の外なら段のファイルと同じ照らしをしてから照らした中身で
    流し、照らせない形と照らしで外れた物は止める（段のファイルが誤りを受け止めても止める）。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.repo = root / "case" / "customer-repo"
        (self.repo / ".git").mkdir(parents=True)
        self.dir = self.repo / "dev"
        self.dir.mkdir()
        for d in (self.repo.parent, self.repo, self.dir):
            os.chmod(d, 0o755)
        self.f = self.dir / "screen_steps.py"
        self.mark = root / "LOADED"
        self.part_mark = root / "PART-LOADED"
        self.other_mark = root / "OTHER-LOADED"
        self.module = "sw_case_part_" + os.urandom(6).hex()     # 試験ごとに別の名前（sys.modules に残らないように）
        self.saved = (list(sys.path), list(sys.meta_path), sw.CaseImports.current)
        self.addCleanup(self.restore)

    def restore(self):
        sys.path[:], sys.meta_path[:], sw.CaseImports.current = self.saved
        for name in [n for n in sys.modules if n.startswith(self.module)]:
            del sys.modules[name]
        self.tmp.cleanup()

    def steps(self, lib, module=None, catch=False):
        self.f.write_text(importing_steps(self.mark, lib, module or self.module, catch=catch), encoding="utf-8")
        os.chmod(self.f, 0o644)

    def part(self, where, text=None, mode=0o644):
        where.parent.mkdir(parents=True, exist_ok=True)
        where.write_text(marking(self.part_mark) if text is None else text, encoding="utf-8")
        os.chmod(where, mode)
        return where

    def stops(self, look=None):
        with self.assertRaises(sw.Stop) as cm:
            sw.load_case(str(self.f), look=look)
        self.assertFalse(self.part_mark.exists(), "止める前に読み込むファイルを流した")
        self.assertFalse(self.other_mark.exists())
        return str(cm.exception)

    def test_sibling_module_runs_checked_source_not_bytecode(self):
        """同じ置き場の部品のファイルは、照らしてから .py の中身を流す（置き場のバイトコードは読まない）。"""
        import importlib.util
        import py_compile
        part = self.part(self.dir / f"{self.module}.py")
        self.steps(self.dir)
        other = Path(self.tmp.name) / "other_part.py"
        other.write_text(marking(self.other_mark), encoding="utf-8")
        py_compile.compile(str(other), cfile=importlib.util.cache_from_source(str(part)), doraise=True,
                           invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
        spec = importlib.util.spec_from_file_location("probe_part", part)      # 前提: ふだんの読み手なら置いた形が流れる
        spec.loader.exec_module(importlib.util.module_from_spec(spec))
        self.assertTrue(self.other_mark.exists())
        self.other_mark.unlink()
        for name, look in (("fake", FakeAccounts(os.stat(part).st_gid).lookup()), ("real", None)):
            with self.subTest(name):
                sys.modules.pop(self.module, None)
                self.part_mark.unlink(missing_ok=True)
                self.mark.unlink(missing_ok=True)
                sw.load_case(str(self.f), look=look)
                self.assertTrue(self.mark.exists() and self.part_mark.exists())
                self.assertFalse(self.other_mark.exists())
                mod = sys.modules[self.module]
                self.assertIsInstance(mod.__spec__.loader, sw._CheckedLoader)
                self.assertEqual(mod.__file__, str(part))
                self.assertEqual(sw.CaseImports.current.refused, [])

    def test_package_and_its_modules_are_checked(self):
        """__init__.py のある置き場と、その中のモジュールも、照らしてから流す。"""
        lib = Path(self.tmp.name) / "lib"
        pkg = lib / self.module
        self.part(pkg / "__init__.py", "")
        self.part(pkg / "sub.py")
        for d in (lib, pkg):
            os.chmod(d, 0o755)
        self.steps(lib, f"{self.module}.sub")
        sw.load_case(str(self.f))
        self.assertTrue(self.part_mark.exists())
        self.assertIsInstance(sys.modules[f"{self.module}.sub"].__spec__.loader, sw._CheckedLoader)
        sys.modules.pop(f"{self.module}.sub")
        sys.modules.pop(self.module)
        self.part_mark.unlink()
        os.chmod(pkg / "sub.py", 0o666)
        msg = self.stops()
        self.assertIn("読み込むファイル", msg)
        self.assertIn(str(pkg / "sub.py"), msg)

    def test_stops_when_someone_else_can_write(self):
        """読み込むファイル・その置き場・上の置き場に本人のほかの人が書き込める形があれば、流す前に止める。"""
        shared = Path(self.tmp.name) / "shared"
        lib = shared / "lib"
        part = self.part(lib / f"{self.module}.py")
        for d in (shared, lib):
            os.chmod(d, 0o755)
        cases = {"file": (part, 0o666, "読み込むファイルが本人の物でないか"),
                 "dir": (lib, 0o757, "読み込むファイルの置き場（親の dir）"),
                 "upper": (shared, 0o757, "読み込むファイルの上の置き場")}
        for name, (where, mode, words) in cases.items():
            for catch in (False, True):
                with self.subTest(name, catch=catch):
                    sys.modules.pop(self.module, None)
                    self.steps(lib, catch=catch)
                    old = stat.S_IMODE(os.stat(where).st_mode)
                    os.chmod(where, mode)
                    msg = self.stops()
                    os.chmod(where, old)
                    self.assertIn(words, msg)
                    self.assertIn("本人だけが書ける形に置くか", msg)
        with self.subTest("fake-group"):          # 読み込むファイルだけを、本人の主でない群が書ける形に見せる
            sys.modules.pop(self.module, None)
            self.steps(lib)
            os.chmod(part, 0o664)
            g = os.stat(part).st_gid
            look = FakeAccounts(g, groups={g: SimpleNamespace(gr_mem=[]), g + 7: SimpleNamespace(gr_mem=[])},
                                fstat=as_owner(part, ME, gid=g + 7)).lookup()
            self.assertIn("読み込むファイルが本人の物でないか", self.stops(look))

    def test_unsupported_forms_stop(self):
        """読み込みの道の外の、照らせない形（バイトコードだけ・__init__.py の無い置き場）は止める。"""
        import py_compile
        lib = Path(self.tmp.name) / "lib"
        lib.mkdir()
        os.chmod(lib, 0o755)
        src = Path(self.tmp.name) / "src.py"
        src.write_text(marking(self.part_mark), encoding="utf-8")
        py_compile.compile(str(src), cfile=str(lib / f"{self.module}.pyc"), doraise=True)
        ns = lib / f"{self.module}_ns"
        self.part(ns / "sub.py")
        os.chmod(ns, 0o755)
        for name, module in (("bytecode", self.module), ("namespace", f"{self.module}_ns.sub")):
            for catch in (False, True):
                with self.subTest(name, catch=catch):
                    self.steps(lib, module, catch=catch)
                    self.assertIn("照らせない形", self.stops())

    def test_trusted_places_are_judged_after_folding(self):
        """読み込みの道の下かは、`..` を畳んでから見る（字の頭が合うだけでは信じない）。"""
        imports = sw.CaseImports(["/r/a"])
        for place, want in (("/r/a/m.py", True), ("/r/a", True), ("/r/a/p/__init__.py", True), ("/r/ab/m.py", False),
                            ("/r/a/../b/m.py", False), ("r/a/m.py", False), ("/r/m.py", False)):
            with self.subTest(place):
                self.assertEqual(imports.trusted(place), want)
        lib = Path(self.tmp.name) / "lib"
        self.part(lib / f"{self.module}.py", mode=0o666)
        os.chmod(lib, 0o755)
        root = Path(next(p for p in sw.START_PATH if os.path.isdir(p)
                         and os.path.realpath(p) == p))   # 道具を読み込んだときの読み込みの道の置き場（リンクの無い道）
        self.assertTrue(sw.CaseImports.install().trusted(root / "x.py"))
        sys.path.insert(0, str(lib))                                    # 道具を読み込んだ後に足された置き場は信じない
        self.assertFalse(sw.CaseImports.install().trusted(lib / f"{self.module}.py"))
        self.steps(str(root) + "/.." * len(root.parts) + str(lib))     # 字の頭は読み込みの道、畳むと lib
        self.assertIn("読み込むファイル", self.stops())

    def test_modules_in_python_places_use_the_normal_reader(self):
        """読み込みの道の下の物（Python と venv の置き場）は、ふだんの読み手のまま流す。"""
        builtin = next(n for n in sorted(sys.builtin_module_names) if n not in sys.modules)   # 組み込みのモジュールも
        for name in ("colorsys", builtin):
            with self.subTest(name):
                sys.modules.pop(name, None)
                self.steps(self.dir, name)
                sw.load_case(str(self.f))
                self.assertNotIsInstance(sys.modules[name].__spec__.loader, sw._CheckedLoader)
                self.assertIs(sys.meta_path[0], sw.CaseImports.current)
                self.assertEqual(sw.CaseImports.current.refused, [])


class IsolatedTest(unittest.TestCase):
    def test_tool_stops_without_isolated_mode(self):
        """道具は -I の無い流しを止める（読み込みの道に PYTHONPATH・利用者の site・今の dir を入れない）。"""
        tool = str(Path(sw.__file__).resolve())
        env = {"PATH": os.environ.get("PATH", "")}
        for flags, code, words in ((["-B"], 2, "-I を付けて"), (["-I", "-B"], 2, "画面の段のファイルがありません")):
            with self.subTest(flags=flags):
                p = subprocess.run([sys.executable, *flags, tool, "--case-steps", "/nonexistent-q/steps.py"],
                                   capture_output=True, text=True, env=env, timeout=60)
                self.assertEqual(p.returncode, code)
                self.assertIn(words, p.stderr)


if __name__ == "__main__":
    unittest.main()
