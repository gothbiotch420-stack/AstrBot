"""Local UI preview with no external services."""

import os
import runpy
import sys
from http.server import HTTPServer
from pathlib import Path


def block_network(event, args):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
        raise PermissionError("Offline preview")


if __name__ == "__main__":
    os.environ.clear()
    sys.addaudithook(block_network)
    app = runpy.run_path(str(Path(__file__).with_name("start-preview.py")))

    class Local(app["Preview"]):
        def end_headers(self):
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self' 'unsafe-inline' data:; connect-src 'self'; form-action 'none'; frame-ancestors 'none'",
            )
            super().end_headers()

        def do_GET(self):
            if self.path == "/":
                return self.reply(200, app["PAGE"].encode())
            if self.path in ("/health", "/policies"):
                return super().do_GET()
            self.send_error(404)

        def do_POST(self):
            self.send_error(403, "Offline preview")

    with HTTPServer(("127.0.0.1", 8765), Local) as server:
        print("http://127.0.0.1:8765", flush=True)
        server.serve_forever()
