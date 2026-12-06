"""
The web server for the phone app. It runs IN PARALLEL with the desktop window,
in a separate thread, and uses the same data.

The phone (on the same WiFi network) opens  http://<laptop-ip>:8000/?k=<code>
The access code is shown on the app's start screen (and in the QR code), so that only
someone next to the station can see the athletes' data.

API (JSON responses; all require the access code ?k=... or the X-Key header):
  GET /api/live            what is happening on the station right now (step, pulse, muscle, push-ups)
  GET /api/sportivi        the list of athletes with their latest assessment
  GET /api/sportiv/<uid>   the profile, assessment history and latest full result
  GET /api/raport/<uid>    the athlete's latest PDF report (download)
"""
import json
import os
import secrets
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import profiles
import report_pdf

WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
TYPES = {".html": "text/html; charset=utf-8", ".js": "application/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".json": "application/json; charset=utf-8",
         ".svg": "image/svg+xml", ".png": "image/png", ".webmanifest": "application/manifest+json"}


def local_ip():
    """The laptop's IP on the local network (sends nothing over the internet)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def athlete_summary(uid, p):
    ses = p.get("sesiuni") or []
    last = ses[-1] if ses else {}
    return {
        "uid": uid, "nume": p.get("nume"), "sport": p.get("sport"),
        "evaluari": len(ses), "ultima_data": last.get("data"),
        "potrivire": last.get("potrivire"),
        "evolutie": (p.get("ultimul_rezultat") or {}).get("evolutie_rezumat"),
    }


class StationServer:
    def __init__(self, live_provider, port=8000):
        self.live_provider = live_provider     # function that returns the live state (dict)
        self.port = port
        self.key = secrets.token_hex(3)        # access code, new on every start
        self.ip = local_ip()
        self.httpd = None
        self.error = None

    @property
    def url(self):
        return f"http://{self.ip}:{self.port}/?k={self.key}"

    def start(self):
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):       # no message for every request
                pass

            def _send(self, code, body, ctype="application/json; charset=utf-8"):
                if isinstance(body, (dict, list)):
                    body = json.dumps(body, ensure_ascii=False, default=float).encode("utf-8")
                elif isinstance(body, str):
                    body = body.encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def _authorized(self, query):
                key = self.headers.get("X-Key") or (query.get("k") or [""])[0]
                return secrets.compare_digest(key, server.key)

            def do_GET(self):
                u = urlparse(self.path)
                q = parse_qs(u.query)
                path = u.path

                if path.startswith("/api/"):
                    if not self._authorized(q):
                        return self._send(401, {"eroare": "wrong access code"})
                    try:
                        if path == "/api/live":
                            return self._send(200, server.live_provider())
                        if path == "/api/sportivi":
                            data = profiles._load_all()
                            items = [athlete_summary(uid, p) for uid, p in data.items()]
                            items.sort(key=lambda a: a.get("ultima_data") or "", reverse=True)
                            return self._send(200, items)
                        if path.startswith("/api/raport/"):
                            uid = path.rsplit("/", 1)[-1]
                            pdf = report_pdf.latest_path(uid)
                            p = profiles.get(uid)
                            if not p or not os.path.isfile(pdf):
                                return self._send(404, {"eroare": "the report does not exist yet"})
                            with open(pdf, "rb") as fh:
                                data = fh.read()
                            name = "".join(ch if ch.isalnum() else "_" for ch in p.get("nume", "athlete"))
                            self.send_response(200)
                            self.send_header("Content-Type", "application/pdf")
                            self.send_header("Content-Disposition", f'attachment; filename="Report_{name}.pdf"')
                            self.send_header("Content-Length", str(len(data)))
                            self.end_headers()
                            self.wfile.write(data)
                            return
                        if path.startswith("/api/sportiv/"):
                            uid = path.rsplit("/", 1)[-1]
                            p = profiles.get(uid)
                            if not p:
                                return self._send(404, {"eroare": "athlete not found"})
                            return self._send(200, p)
                    except Exception as e:                       # do not stop the server
                        return self._send(500, {"eroare": str(e)})
                    return self._send(404, {"eroare": "unknown address"})

                # the phone app files
                name = "index.html" if path in ("/", "") else path.lstrip("/")
                full = os.path.normpath(os.path.join(WEB_DIR, name))
                if not full.startswith(WEB_DIR) or not os.path.isfile(full):
                    return self._send(404, "Not found", "text/plain; charset=utf-8")
                with open(full, "rb") as f:
                    ext = os.path.splitext(full)[1]
                    return self._send(200, f.read(), TYPES.get(ext, "application/octet-stream"))

        try:
            self.httpd = ThreadingHTTPServer(("0.0.0.0", self.port), Handler)
        except OSError as e:                     # the port is in use
            self.error = f"port {self.port} is in use ({e})"
            print("[WEB]", self.error)
            return False
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        print(f"[WEB] Phone app: {self.url}")
        return True

    def stop(self):
        if self.httpd:
            self.httpd.shutdown()
