"""Tiny local server for the dashboard. Binds to 127.0.0.1 only."""
import json
import mimetypes
import re
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from .config import DASHBOARD, OUTPUT, load_profile
from .store import STATUSES, load_jobs, save_jobs, today

EDITABLE = {"status", "notes", "applied_on", "starred"}
_lock = threading.Lock()


def _jobs_payload():
    out = []
    for j in load_jobs().values():
        d = {k: v for k, v in j.items() if k != "description"}
        d["snippet"] = (j.get("description") or "")[:1400]
        out.append(d)
    return out


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _file(self, base, rel):
        base = Path(base).resolve()
        p = (base / unquote(rel)).resolve()
        if base not in p.parents and p != base or not p.is_file():
            return self._send(404, {"error": "not found"})
        ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        self._send(200, p.read_bytes(), ctype)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/api/jobs":
            return self._send(200, _jobs_payload())
        if path == "/api/stats":
            from .cli import build_stats
            return self._send(200, build_stats())
        if path == "/api/profile":
            p = load_profile()
            return self._send(200, {"name": p.get("name"), "tracks": {k: v["label"] for k, v in p.get("tracks", {}).items()},
                                    "min_lpa": p.get("pay", {}).get("min_lpa"), "statuses": STATUSES})
        if path.startswith("/files/"):
            return self._file(OUTPUT, path[len("/files/"):])
        if path in ("/", ""):
            path = "/index.html"
        return self._file(DASHBOARD, path.lstrip("/"))

    def do_POST(self):
        m = re.fullmatch(r"/api/jobs/([0-9a-f]{6,40})", urlsplit(self.path).path)
        if not m:
            return self._send(404, {"error": "not found"})
        if self.headers.get("Origin") and not re.match(r"https?://(127\.0\.0\.1|localhost)(:\d+)?$", self.headers["Origin"]):
            return self._send(403, {"error": "forbidden origin"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0)) or 0) or b"{}")
        except Exception:
            return self._send(400, {"error": "bad json"})
        with _lock:
            jobs = load_jobs()
            j = jobs.get(m.group(1))
            if not j:
                return self._send(404, {"error": "no such job"})
            for k, v in body.items():
                if k not in EDITABLE:
                    continue
                if k == "status":
                    if v not in STATUSES:
                        return self._send(400, {"error": "bad status"})
                    if v != j.get("status"):
                        j.setdefault("history", []).append({"status": v, "date": today()})
                    if v == "applied" and not j.get("applied_on"):
                        j["applied_on"] = today()
                j[k] = v
            save_jobs(jobs)
        return self._send(200, {"ok": True, "job": {k: v for k, v in j.items() if k != "description"}})


def serve(port=8765, open_browser=True):
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    url = f"http://localhost:{port}/"
    print(f"Dashboard running at {url}  (Ctrl+C to stop)")
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
