import http.client
import socket
from common import ip, payload

address = socket.gethostbyname("cdn.cn.test")
assert address == ip(97)
conn = http.client.HTTPConnection(address, 8080, timeout=5)
conn.request("GET", "/file")
reply = conn.getresponse()
assert reply.status == 200 and reply.getheader("Peer") == ip(2)
assert reply.read() == payload
print("native cdn.cn.test", address, reply.status, reply.getheader("Peer"), len(payload))
