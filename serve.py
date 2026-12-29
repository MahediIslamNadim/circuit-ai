#!/usr/bin/env python3
"""Circuit AI — Unified Dev Server.

Serves frontend static files + proxies API requests to the FastAPI backend.
No Next.js server needed!
"""
from __future__ import annotations

import http.server
import json
import mimetypes
import os
import socketserver
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

BACKEND_URL = os.environ.get("BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")
FRONTEND_DIR = os.path.realpath(os.path.join(os.path.dirname(__file__), "frontend", "out"))
HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "3000"))
MAX_PROXY_BODY_BYTES = 25 * 1024 * 1024  # 25 MB


def _is_within_frontend(candidate: str) -> bool:
    """Ensure resolved path stays strictly inside FRONTEND_DIR (prevents path traversal)."""
    real_candidate = os.path.realpath(candidate)
    try:
        return os.path.commonpath([FRONTEND_DIR, real_candidate]) == FRONTEND_DIR
    except ValueError:
        return False


class ProxyHandler(http.server.SimpleHTTPRequestHandler):
    def _resolve_path(self, raw_path: str) -> str | None:
        """Map URL path to a safe filesystem path inside FRONTEND_DIR."""
        clean_path = urllib.parse.unquote(raw_path.split("?", 1)[0])
        rel_path = clean_path.lstrip("/")
        local_path = os.path.realpath(os.path.join(FRONTEND_DIR, rel_path))

        if not _is_within_frontend(local_path):
            return None

        if os.path.isfile(local_path):
            return local_path

        if not clean_path.endswith(".html"):
            html_path = local_path + ".html"
            if _is_within_frontend(html_path) and os.path.isfile(html_path):
                return html_path

        if clean_path.endswith("/") or clean_path == "":
            idx = os.path.join(local_path, "index.html")
            if _is_within_frontend(idx) and os.path.isfile(idx):
                return idx

        return None

    def do_GET(self):
        if self.path.startswith("/api/") or self.path.startswith("/docs") or self.path == "/openapi.json":
            self.proxy_to_backend()
            return

        local_path = self._resolve_path(self.path)
        if local_path:
            self._serve_file(local_path)
        else:
            self.proxy_to_backend()

    def do_POST(self):
        self.proxy_to_backend()

    def do_PUT(self):
        self.proxy_to_backend()

    def do_PATCH(self):
        self.proxy_to_backend()

    def do_DELETE(self):
        self.proxy_to_backend()

    def do_OPTIONS(self):
        self.proxy_to_backend()

    def proxy_to_backend(self):
        target_url = f"{BACKEND_URL}{self.path}"
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
            if content_length < 0 or content_length > MAX_PROXY_BODY_BYTES:
                err_bytes = json.dumps({"error": "Request body too large"}).encode("utf-8")
                self.send_response(413)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(err_bytes)))
                self.end_headers()
                self.wfile.write(err_bytes)
                return

            body = self.rfile.read(content_length) if content_length > 0 else None

            req = urllib.request.Request(target_url, data=body, method=self.command)
            for header_name in ("Content-Type", "Accept", "Authorization"):
                val = self.headers.get(header_name)
                if val:
                    req.add_header(header_name, val)

            with urllib.request.urlopen(req, timeout=120) as resp:
                resp_body = resp.read()
                self.send_response(resp.status)
                for h, v in resp.getheaders():
                    if h.lower() not in ("transfer-encoding", "connection", "content-length"):
                        self.send_header(h, v)
                if not resp.getheader("Access-Control-Allow-Origin"):
                    self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Content-Length", str(len(resp_body)))
                self.end_headers()
                self.wfile.write(resp_body)

        except urllib.error.HTTPError as exc:
            resp_body = exc.read()
            self.send_response(exc.code)
            self.send_header("Content-Type", exc.headers.get("Content-Type", "application/json"))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(resp_body)))
            self.end_headers()
            self.wfile.write(resp_body)
        except Exception as exc:
            error_bytes = json.dumps({"error": str(exc)}).encode("utf-8")
            self.send_response(502)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(error_bytes)))
            self.end_headers()
            self.wfile.write(error_bytes)

    def _serve_file(self, path: str):
        content_type, _ = mimetypes.guess_type(path)
        if not content_type:
            content_type = "application/octet-stream"
        with open(path, "rb") as fh:
            data = fh.read()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt, *args):
        if any(m in fmt for m in ("GET /", "POST", "PUT", "PATCH", "DELETE")):
            print(f"[SERVER] {self.client_address[0]} - {fmt % args}")


class ReusableThreadingTCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def start_backend():
    env = os.environ.copy()
    backend_dir = os.path.join(os.path.dirname(__file__), "backend")
    env["PYTHONPATH"] = backend_dir
    log_path = os.path.join(tempfile.gettempdir(), "circuit_ai_backend.log")
    log_file = open(log_path, "w", encoding="utf-8")

    proc = subprocess.Popen(
        [sys.executable, "main.py"],
        cwd=backend_dir,
        env=env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )
    print(f"[BACKEND] Starting (PID {proc.pid}, log: {log_path})...")

    for i in range(30):
        try:
            with urllib.request.urlopen(f"{BACKEND_URL}/", timeout=1):
                print("[BACKEND] Ready!")
                return proc, log_file
        except OSError:
            time.sleep(1)
            if i % 5 == 4:
                print(f"[BACKEND] Waiting... ({i + 1}s)")
    print("[WARN] Backend may not be ready")
    return proc, log_file


if __name__ == "__main__":
    backend_proc, backend_log = start_backend()

    with ReusableThreadingTCPServer((HOST, PORT), ProxyHandler) as httpd:
        print("[SERVER] ========================================")
        print(f"[SERVER] Circuit AI running on http://{HOST}:{PORT}")
        print("[SERVER] ========================================")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n[SERVER] Shutting down...")
        finally:
            backend_proc.terminate()
            try:
                backend_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                backend_proc.kill()
            backend_log.close()
