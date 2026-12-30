import contextlib
import io
import json
import socket
import tempfile
import threading
import unittest
from pathlib import Path

import lab


class Fixture(unittest.TestCase):
    def test_loopback(self):
        for cls, handler in [(lab.socketserver.UDPServer, lab.DNS),
                             (lab.socketserver.TCPServer, lab.HTTP)]:
            with cls(('127.0.0.1', 0), handler) as server:
                server.reply_ip = lab.SERVICE
                server.timeout = 3
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    thread = threading.Thread(target=server.handle_request)
                    thread.start()
                    if handler is lab.DNS:
                        query = (b'\x12\x34\x01\x00\x00\x01' + bytes(6)
                                 + b'\x17active-0123456789abcdef\x02m0\x04test\0\0\1\0\1')
                        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                            sock.settimeout(3)
                            sock.sendto(query, server.server_address)
                            data = sock.recv(512)
                            self.assertEqual(data[:2], query[:2])
                            self.assertEqual(socket.inet_ntoa(data[-4:]), lab.SERVICE)
                    else:
                        conn = lab.http.client.HTTPConnection(*server.server_address, timeout=3)
                        conn.request('GET', '/active-0123456789abcdef.m0.test')
                        self.assertEqual(conn.getresponse().read(), b'active-0123456789abcdef.m0.test')
                        conn.close()
                    thread.join()
                self.assertEqual(json.loads(output.getvalue())['source'], '127.0.0.1')

    def test_audit(self):
        token = '0123456789abcdef'
        rows = []
        for phase, dp, hp in [('before', 53, 8080), ('active', 5354, 8081), ('after', 53, 8080)]:
            name = f'{phase}-{token}.m0.test'
            rows.extend([dict(event='dns', name=name, source=lab.CLIENT, port=dp, positive=True),
                         dict(event='http', name=name, source=lab.CLIENT, port=hp, sent=len(name))])
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            path = Path(tmp) / 'target.jsonl'

            def check(events):
                path.write_text(''.join(json.dumps(r)+'\n' for r in events))
                lab.audit(path, token)

            check(rows)
            for bad in [rows[:-1], rows+[dict(rows[2], port=53)], rows+[rows[3]],
                        [dict(rows[0], source='127.0.0.1')]+rows[1:]]:
                with self.assertRaises(ValueError):
                    check(bad)
