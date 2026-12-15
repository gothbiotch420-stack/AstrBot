import subprocess
import sys
import unittest
from pathlib import Path


class OfflineTest(unittest.TestCase):
    def test_preview(self):
        source = Path(__file__).with_name("offline.py")
        script = source.read_text().split("    with HTTPServer(")[0]
        script += """
    import io
    class Request:
        def makefile(self, *args):
            return io.BytesIO(self.request)
        def sendall(self, data):
            self.result += bytes(data)
    for route, status in [('GET /',200), ('GET /health',200), ('GET /policies',200), ('POST /checkout',403)]:
        req = Request()
        req.request = (route + ' HTTP/1.0\\r\\n\\r\\n').encode()
        req.result = b''
        Local(req, ('127.0.0.1', 1234), None)
        assert int(req.result.split()[1]) == status
        assert b'Content-Security-Policy' in req.result
        if route == 'GET /':
            assert app['PAGE'].encode() in req.result
"""
        subprocess.run(
            [sys.executable, "-"],
            cwd=source.parent,
            input=script,
            text=True,
            check=True,
        )
