import os
from http.server import BaseHTTPRequestHandler, HTTPServer

PAGE = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>KISHIN AI</title><style>body{background:#100d11;color:#d0d0d6;font:18px system-ui;display:grid;place-items:center;min-height:90vh;text-align:center}main{padding:2rem;border:1px solid #a51e35;border-radius:12px}h1{letter-spacing:.12em}p{color:#e07182}</style><main><h1>KISHIN AI</h1><p>HOUSE OF KIJO · THE DIGITAL TEMPTATION</p>Private setup in progress.<br>AI conversations are not available yet.</main></html>"""

class Preview(BaseHTTPRequestHandler):
    def do_GET(self):
        body = PAGE.encode() if self.path == "/" else b"OK" if self.path == "/health" else b"Not found"
        self.send_response(200 if self.path in ("/", "/health") else 404)
        self.send_header("Content-Type", "text/html; charset=utf-8" if self.path == "/" else "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

HTTPServer(("0.0.0.0", int(os.environ.get("PORT", "10000"))), Preview).serve_forever()
