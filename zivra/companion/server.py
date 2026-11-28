"""Opt-in IPv4 loopback prototype. The static shell and the authenticated reads have separate routes."""
from collections import deque
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
from threading import BoundedSemaphore, Lock, Thread
from time import monotonic

import psutil
from zivra.productivity.routines import Routines
from zivra.productivity.tasks import Tasks

ASSETS = Path(__file__).resolve().parents[1] / "resources" / "companion"
STATIC = {"/": ("index.html", "text/html; charset=utf-8"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css","text/css"), "/sw.js": ("sw.js","text/javascript"),
          "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json"),
          "/icon.png": ("icon.png", "image/png"), "/icon-512.png": ("icon-512.png", "image/png")}
READS = {"/api/v1/home", "/api/v1/tasks", "/api/v1/history"}


class Refused(Exception):
    def __init__(self, status):
        self.status = status


def digest(text):
    return sha256(text.encode()).digest()


class Access:
    """One paired session; refresh, disconnect and stopping the server discard its grant."""
    def __init__(self, clock=monotonic):
        self.clock = clock
        self.lock = Lock()
        self.attempts = deque()
        self.requests = deque()
        self.pair_key = self.session = None
        self.name = ""
        self.pair_until = self.until = 0

    def issue(self):
        with self.lock:
            code = secrets.token_urlsafe(16)
            self.pair_key, self.pair_until = digest(code), self.clock() + 120
            return code

    def limit(self, pairing=False):
        with self.lock:
            now = self.clock()
            bucket, count = (self.attempts, 6) if pairing else (self.requests, 120)
            while bucket and bucket[0] <= now - 60:
                bucket.popleft()
            if len(bucket) >= count:
                raise Refused(429)
            bucket.append(now)

    def pair(self, code, name):
        with self.lock:
            now = self.clock()
            if not self.pair_key or now >= self.pair_until or not secrets.compare_digest(digest(code), self.pair_key):
                raise Refused(401)
            token = secrets.token_urlsafe(32)
            self.pair_key = None
            self.session, self.name, self.until = digest(token), name, now + 900
            return {"token": token, "expires_in": 900, "device": name}

    def authorized(self, header, *, disconnect=False):
        with self.lock:
            if (not header.startswith("Bearer ") or len(header) > 128 or self.clock() >= self.until or
                    not self.session or not secrets.compare_digest(self.session, digest(header[7:]))):
                raise Refused(401)
            if disconnect:
                self.session = None
                self.name = ""

    def status(self):
        with self.lock:
            now = self.clock()
            return (self.name if self.session and now < self.until else "",
                    bool(self.pair_key and now < self.pair_until))

    def revoke(self):
        with self.lock:
            self.pair_key = self.session = None
            self.name = ""


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 4

    def __init__(self, directory):
        self.slots = BoundedSemaphore(4)
        self.access = Access()
        self.directory = directory
        self.model = ""
        super().__init__(("127.0.0.1", 0), Handler)
        self.host = f"127.0.0.1:{self.server_port}"
        self.origin = "http://" + self.host
        self.thread = Thread(target=self.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()

    def process_request(self, request, client_address):
        if not self.slots.acquire(False):
            self.shutdown_request(request)
            return
        request.settimeout(2)
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()

    def stop(self):
        self.access.revoke()
        self.shutdown()
        self.server_close()
        self.thread.join()


class Handler(BaseHTTPRequestHandler):
    # Request lines could contain credentials supplied by an incorrect client.
    def log_message(self, *args):
        pass

    def reply(self, status, data, kind="application/json"):
        raw = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        self.end_headers()
        self.wfile.write(raw)

    def route(self):
        server = self.server
        if self.headers.get_all("Host") != [server.host]:
            raise Refused(403)
        origins = self.headers.get_all("Origin", [])
        if origins and origins != [server.origin]:
            raise Refused(403)
        if self.headers.get("Sec-Fetch-Site") == "cross-site" or self.headers.get("Transfer-Encoding"):
            raise Refused(403)
        if "?" in self.path or "#" in self.path:
            raise Refused(400)
        if self.command == "GET" and self.path in STATIC:
            filename, kind = STATIC[self.path]
            self.reply(200, (ASSETS/filename).read_bytes(), kind)
            return
        server.access.limit()
        if self.command == "GET" and self.path == "/api/v1/health":
            self.reply(200, {"version": 1})
            return
        if self.command == "POST":
            if origins != [server.origin] or self.headers.get_all("Content-Type") != ["application/json"]:
                raise Refused(403)
            lengths = self.headers.get_all("Content-Length", [])
            if len(lengths) != 1 or not lengths[0].isdigit() or len(lengths[0]) > 4 or int(lengths[0]) > 512:
                raise Refused(413)
            def unique(pairs):
                if len(dict(pairs)) != len(pairs):
                    raise ValueError("Duplicate field")
                return dict(pairs)
            payload = json.loads(self.rfile.read(int(lengths[0])), object_pairs_hook=unique)
            if self.path == "/api/v1/pair":
                server.access.limit(pairing=True)
                if (not isinstance(payload, dict) or set(payload) != {"code","device"}
                        or not isinstance(payload["code"], str) or not isinstance(payload["device"], str)
                        or not payload["device"].isprintable() or not 1 <= len(payload["device"].strip()) <= 40):
                    raise Refused(400)
                self.reply(200, server.access.pair(payload["code"], payload["device"].strip()))
                return
            if self.path == "/api/v1/disconnect" and payload == {}:
                server.access.authorized(self.headers.get("Authorization",""), disconnect=True)
                self.reply(200, {})
                return
            raise Refused(404)
        if self.path not in READS or self.command != "GET":
            raise Refused(404)
        if self.headers.get("Content-Length") not in (None,"0"):
            raise Refused(400)
        token = self.headers.get("Authorization","")
        server.access.authorized(token)
        if self.path == "/api/v1/history":
            result = {"runs": Routines(server.directory).history()}
        else:
            tasks = Tasks(server.directory).rows()
            if self.path == "/api/v1/tasks":
                result = {"tasks": [{"title": t[2], "priority": t[4], "due": t[5], "done": bool(t[6])} for t in tasks]}
            else:
                result = {"model": server.model or None, "open_tasks": sum(not t[6] for t in tasks),
                          "cpu_percent": psutil.cpu_percent(interval=0.1), "ram_percent": psutil.virtual_memory().percent}
        server.access.authorized(token)
        self.reply(200, result)

    def do_GET(self):
        try:
            self.route()
        except Refused as error:
            self.reply(error.status, {"error": error.status})
        except (ValueError, RecursionError):
            self.reply(400, {"error": 400})
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            pass
        except Exception:
            self.reply(503, {"error": "Read unavailable"})

    do_POST = do_GET
