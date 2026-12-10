"""Serve the built web UI and forward /api/* to the backend (native install, no nginx needed).

The same production build is used as in Docker (built with VITE_API_URL=/api), so the
browser talks to one address. Python standard library only.

    python scripts/serve_web.py --dist prism-frontend/dist --backend http://127.0.0.1:8000 --port 8080
"""
from __future__ import annotations

import argparse
import mimetypes
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOP_BY_HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailers",
              "transfer-encoding", "upgrade", "host", "content-length"}
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                                "img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; "
                                "object-src 'none'; base-uri 'self'; frame-ancestors 'none'"),
}
MAX_BODY = 250 * 1024 * 1024  # same limit as nginx.conf


def make_handler(dist: Path, backend: str):
    dist = dist.resolve()

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):  # one short line per request, no query strings
            print(f"{self.address_string()} {self.command} {self.path.split('?')[0]} -> {args[1] if len(args) > 1 else ''}",
                  flush=True)

        def _send(self, status, body: bytes, headers: dict):
            self.send_response(status)
            for key, value in {**headers, **SECURITY_HEADERS}.items():
                self.send_header(key, value)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _proxy(self):
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                return self._send(413, b'{"detail":"Upload too large"}', {"Content-Type": "application/json"})
            body = self.rfile.read(length) if length else None
            headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP_BY_HOP}
            headers["X-Real-IP"] = self.client_address[0]
            request = urllib.request.Request(backend + self.path[len("/api"):] or "/", data=body,
                                             method=self.command, headers=headers)
            try:
                with urllib.request.urlopen(request, timeout=300) as response:
                    status, payload, reply_headers = response.status, response.read(), response.headers
            except urllib.error.HTTPError as error:
                status, payload, reply_headers = error.code, error.read(), error.headers
            except (urllib.error.URLError, OSError):
                return self._send(502, b'{"detail":"PRISM backend is not reachable"}', {"Content-Type": "application/json"})
            self._send(status, payload, {k: v for k, v in reply_headers.items() if k.lower() not in HOP_BY_HOP})

        def _static(self):
            relative = self.path.split("?")[0].lstrip("/") or "index.html"
            target = (dist / relative).resolve()
            if dist not in target.parents and target != dist or not target.is_file():
                target = dist / "index.html"  # single-page app: unknown paths load the app
            content_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            cache = "no-cache" if target.name == "index.html" else "public, max-age=86400"
            self._send(200, target.read_bytes(), {"Content-Type": content_type, "Cache-Control": cache})

        def _route(self):
            if self.path == "/api" or self.path.startswith("/api/"):
                return self._proxy()
            if self.command in ("GET", "HEAD"):
                return self._static()
            return self._send(405, b"Method not allowed", {"Content-Type": "text/plain"})

        do_GET = do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = _route

    return Handler


def main(argv=None):
    root = Path(__file__).resolve().parents[1]
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dist", default=str(root / "prism-frontend" / "dist"))
    p.add_argument("--backend", default="http://127.0.0.1:8000")
    p.add_argument("--host", default="0.0.0.0")
    p.add_argument("--port", type=int, default=8080)
    args = p.parse_args(argv)
    dist = Path(args.dist)
    if not (dist / "index.html").is_file():
        raise SystemExit(f"web UI build not found in {dist} (run the installer, or npm run build)")
    mimetypes.add_type("text/javascript", ".js")
    mimetypes.add_type("font/woff2", ".woff2")
    server = ThreadingHTTPServer((args.host, args.port), make_handler(dist, args.backend.rstrip("/")))
    print(f"PRISM web UI on http://{args.host}:{args.port} (API forwarded to {args.backend})", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
