import http.server
import socket
import threading
import subprocess

from common import ip, payload


class File(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        print('HTTP', self.connection.getsockname()[0], self.client_address[0], len(payload))
        self.send_response(200)
        self.send_header('Peer', self.client_address[0])
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


class Target(http.server.ThreadingHTTPServer):
    def get_request(self):
        connection, peer = super().get_request()
        print('ACCEPT', connection.getsockname()[0], peer[0])
        return connection, peer


def resolver(last):
    sock = socket.socket(type=socket.SOCK_DGRAM)
    sock.bind((ip(last), 53))
    while True:
        data, peer = sock.recvfrom(2048)
        labels = []
        offset = 12
        while data[offset]:
            n = data[offset]
            labels.append(data[offset+1:offset+1+n].decode())
            offset += n + 1
        print('DNS', last, peer[0], '.'.join(labels))
        response = data[:2] + bytes.fromhex('8180 0001 0001 0000 0000') + data[12:offset+5]
        response += bytes.fromhex('c00c 0001 0001 0000001e 0004') + socket.inet_aton(ip(last-1))
        sock.sendto(response, peer)


for last in [65, 81, 97, 105, 66, 82, 98, 106]:
    subprocess.run(['ip', 'addr', 'add', ip(last)+'/32', 'dev', 'eth0'], check=True)
subprocess.run(['ip', 'route', 'add', '172.30.77.128/28', 'via', ip(3)], check=True)
for last in [66, 82, 98, 106]:
    threading.Thread(target=resolver, args=(last,), daemon=True).start()
Target(('', 8080), File).serve_forever()
