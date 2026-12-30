from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import hashlib
import http.client
import math
import subprocess
import socket
import statistics
import struct
import sys
from threading import Barrier
import time

from common import ip, payload, policy_args, pushed_options


def fetch(last, expected, verbose=True, start_gate=None):
    address = ip(last)
    choice = subprocess.check_output([*policy_args(pushed_options()), address], text=True).strip()
    assert choice == expected, (address, choice, expected)
    if start_gate is not None:
        start_gate.wait(timeout=5)
    start = time.monotonic()
    with closing(http.client.HTTPConnection(address, 8080, timeout=4)) as conn:
        conn.request('GET', '/file')
        response = conn.getresponse()
        data = response.read()
        peer = response.getheader('Peer')
    ms = (time.monotonic()-start)*1000
    if verbose:
        print(address, choice, peer, len(data), round(ms, 2), 'ms')
    assert choice != 'reject', (address, '断线后仍收到响应')
    assert peer == {'direct': ip(2), 'proxy': ip(3), 'vpn': ip(130)}[choice]
    assert response.status == 200 and hashlib.sha256(data).digest() == hashlib.sha256(payload).digest()
    return ms


def query(name, answer, tcp=False):
    labels = b''.join(bytes([len(label)]) + label.encode() for label in name.split('.'))
    packet = struct.pack('!6H', 42, 256, 1, 0, 0, 0) + labels + b'\0\0\1\0\1'
    with socket.socket(type=socket.SOCK_STREAM if tcp else socket.SOCK_DGRAM) as sock:
        sock.settimeout(3)
        sock.connect((ip(110), 53))
        if tcp:
            sock.sendall(struct.pack('!H', len(packet)) + packet)
            stream = sock.makefile('rb')
            size = stream.read(2)
            if not size:
                raise ConnectionAbortedError('未收到 DNS 长度，连接已关闭')
            reply = stream.read(int.from_bytes(size, 'big'))
        else:
            sock.send(packet)
            reply = sock.recv(2048)
    assert reply[:2] == packet[:2] and reply[2] & 128
    status = reply[3] & 15
    if answer is None:
        assert status == 2 and reply[6:8] == bytes(2), status
        print(name, 'SERVFAIL')
    else:
        assert status == 0 and socket.inet_ntoa(reply[-4:]) == ip(answer)
        print('TCP' if tcp else 'UDP', name, ip(answer))
        return reply[-1]


def blocked(last, choice):
    try:
        fetch(last, choice)
    except (ConnectionError, TimeoutError):
        print(ip(last), 'blocked')
        return
    raise AssertionError('断线后仍可下载')


def measure(target, start_gate):
    last, choice = target
    samples = []
    for _ in range(20):
        try:
            samples.append(fetch(last, choice, False, start_gate))
        except TimeoutError:
            samples.append(None)
    print(f'samples {phase} {choice}', ','.join('timeout' if ms is None else f'{ms:.4f}' for ms in samples))
    completed = sorted(ms for ms in samples if ms is not None)
    if not completed:
        return f'{phase} {choice} n=20 timeout=20'
    median = statistics.median(completed)
    p95 = completed[math.ceil(len(completed) * .95) - 1]
    return f'{phase} {choice} n=20 timeout={20-len(completed)} median={median:.2f}ms p95={p95:.2f}ms'


phase = sys.argv[1]
if phase in ['native', 'single', 'parallel']:
    targets = [(97, 'direct')]
    if phase == 'parallel':
        targets += [(105, 'proxy'), (81, 'vpn')]
    start_gate = Barrier(len(targets)) if phase == 'parallel' else None
    with ThreadPoolExecutor(max_workers=len(targets)) as pool:
        for line in pool.map(lambda target: measure(target, start_gate), targets):
            print(line)
    sys.exit(0)

home_answer = {'first': 65, 'vpn-down': None}.get(phase, 81)
fetch(query('cdn.cn.test', 97), 'direct')
home = query('nas.home.test', home_answer)
if phase == 'vpn-down':
    blocked(65, 'reject')
else:
    fetch(home, 'vpn')
    fetch(81 if phase == 'first' else 65, 'direct')

query('nas.home.test', home_answer, tcp=True)
query('cdn.cn.test', 97, tcp=True)
if phase == 'proxy-down':
    blocked(105, 'proxy')
    for tcp in [False, True]:
        try:
            query('www.world.test', None, tcp)
        except (ConnectionError, TimeoutError) as error:
            print('TCP' if tcp else 'UDP', 'www.world.test 无应答', type(error).__name__)
else:
    fetch(query('www.world.test', 105), 'proxy')
    query('www.world.test', 105, tcp=True)
