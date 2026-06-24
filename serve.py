#!/usr/bin/env python3
"""Circuit AI — Unified Dev Server
Serves frontend static files + proxies API to backend.
No Next.js server needed!
"""
import os, sys, json, subprocess, http.server, socketserver
import urllib.request, urllib.error, mimetypes, threading, time

BACKEND_URL = os.environ.get("BACKEND_URL", "http://127.0.0.1:8000")
FRONTEND_DIR = os.path.join(os.path.dirname(__file__), "frontend", "out")
PORT = int(os.environ.get("PORT", "3000"))

class ProxyHandler(http.server.SimpleHTTPRequestHandler):
    def _resolve_path(self, path):
        """Map URL path to filesystem path, handling extensionless routes."""
        # Remove query string
        path = path.split("?")[0]

        # Try exact file match
        local_path = os.path.join(FRONTEND_DIR, path.lstrip("/"))
        if os.path.isfile(local_path):
            return local_path

        # Try with .html extension
        if not path.endswith(".html"):
            html_path = local_path + ".html"
            if os.path.isfile(html_path):
                return html_path

        # Try index.html for directory
        if path.endswith("/") or path == "":
            idx = os.path.join(local_path, "index.html")
            if os.path.isfile(idx):
                return idx

        return None

    def do_GET(self):
        # API proxy — everything starting with /api/
        if self.path.startswith("/api/") or self.path.startswith("/docs"):
            self.proxy_to_backend()
            return

        # Static files — resolve the path
        local_path = self._resolve_path(self.path)
        if local_path:
            self._serve_file(local_path)
        else:
            # Proxy to backend (for / or other root paths)
            self.proxy_to_backend()

    def do_POST(self):
        self.proxy_to_backend()

    def do_OPTIONS(self):
        self.proxy_to_backend()

    def proxy_to_backend(self):
        target_url = f"{BACKEND_URL}{self.path}"
        try:
            content_length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(content_length) if content_length > 0 else None

            req = urllib.request.Request(target_url, data=body, method=self.command)
            for h in ["Content-Type", "Accept"]:
                v = self.headers.get(h)
                if v:
                    req.add_header(h, v)

            with urllib.request.urlopen(req, timeout=120) as resp:
                resp_body = resp.read()
                self.send_response(resp.status)
                for h, v in resp.getheaders():
                    if h.lower() not in ("transfer-encoding", "connection"):
                        self.send_header(h, v)
                if not resp.getheader("Access-Control-Allow-Origin"):
                    self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Content-Length", str(len(resp_body)))
                self.end_headers()
                self.wfile.write(resp_body)

        except urllib.error.HTTPError as e:
            resp_body = e.read()
            self.send_response(e.code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(resp_body)
        except Exception as e:
            error = json.dumps({"error": str(e)})
            self.send_response(502)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(error)

    def _serve_file(self, path):
        content_type, _ = mimetypes.guess_type(path)
        if not content_type:
            content_type = "application/octet-stream"
        with open(path, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt, *args):
        if "GET /" in fmt or "POST" in fmt:
            print(f"[SERVER] {self.client_address[0]} - {fmt % args}")

def start_backend():
    env = os.environ.copy()
    env["PYTHONPATH"] = os.path.join(os.path.dirname(__file__), "backend")
    proc = subprocess.Popen(
        [sys.executable, "main.py"],
        cwd=os.path.join(os.path.dirname(__file__), "backend"),
        env=env,
        stdout=open("/tmp/circuit_ai_backend.log", "w"),
        stderr=subprocess.STDOUT,
    )
    print(f"[BACKEND] Starting (PID {proc.pid})...")

    for i in range(30):
        try:
            urllib.request.urlopen(f"{BACKEND_URL}/", timeout=1)
            print(f"[BACKEND] Ready on port 8000!")
            return proc
        except:
            time.sleep(1)
            if i % 5 == 4:
                print(f"[BACKEND] Waiting... ({i+1}s)")
    print("[WARN] Backend may not be ready")
    return proc

if __name__ == "__main__":
    backend_proc = start_backend()

    # Allow port reuse
    socketserver.TCPServer.allow_reuse_address = True

    with socketserver.TCPServer(("", PORT), ProxyHandler) as httpd:
        print(f"[SERVER] ========================================")
        print(f"[SERVER] Circuit AI running on http://localhost:{PORT}")
        print(f"[SERVER] ========================================")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n[SERVER] Shutting down...")
            backend_proc.terminate()
            backend_proc.wait()
