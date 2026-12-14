"""Image-only gateway for AgentArts vision input.

Expose this gateway, never the main demo server, to a public HTTPS ingress.
"""

from __future__ import annotations

import argparse
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from app.textbooks import render_page, valid_page_signature


PAGE_PATH = re.compile(r"/api/textbooks/(grade[789]_(?:up|down))/pages/(\d+)\.png")


class PageHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        match = PAGE_PATH.fullmatch(parsed.path)
        if not match:
            self.send_error(404)
            return
        slug, page = match.group(1), int(match.group(2))
        params = parse_qs(parsed.query)
        if not valid_page_signature(slug, page, params.get("expires", [""])[0], params.get("sig", [""])[0]):
            self.send_error(403, "Invalid or expired signature")
            return
        try:
            body = render_page(slug, page).read_bytes()
        except (FileNotFoundError, ValueError, RuntimeError):
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "private, max-age=300")
        self.end_headers()
        self.wfile.write(body)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=7902)
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), PageHandler)
    print(f"Textbook image gateway: http://{args.host}:{args.port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
