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
from threading import Barrier, Lock
import time

from common import ip, payload, policy_args, pushed_options


output_lock = Lock()


def report(line):
    with output_lock:
        print(line, flush=True)


def fetch(last, expected, verbose=True, start_gate=None, sample=0, bind_port=None):
    address = ip(last)
    choice = subprocess.check_output([*policy_args(pushed_options()), address], text=True).strip()
    assert choice == expected, (address, choice, expected)
    if start_gate is not None:
        start_gate.wait(timeout=5)
    start = time.monotonic()
    stage = 'connect'
    with socket.socket() as sock, closing(http.client.HTTPConnection(address, 8080, timeout=4)) as conn:
        sock.settimeout(conn.timeout)
        if bind_port:
            if phase != 'parallel':
                # 两次下载的对照需要允许重绑，避免将 bind 失败误判为握手超时。
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(('10.78.0.1', bind_port))
        try:
            sock.connect((address, conn.port))
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            # HTTP/1.0 会关闭连接。保留原描述符，以便读取超时现场。
            conn.sock = sock.dup()
            stage = 'request'
            conn.request('GET', '/file')
            stage = 'headers'
            response = conn.getresponse()
            stage = 'body'
            data = response.read()
            peer = response.getheader('Peer')
        except TimeoutError:
            local, port = sock.getsockname()
            state = sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_INFO, 1)[0]
            report(f'timeout {phase} {choice} sample={sample} stage={stage} '
                  f'{local}:{port}->{address}:8080 state={state} ms={(time.monotonic()-start)*1000:.2f}')
            raise
        _, port = sock.getsockname()
    ms = (time.monotonic()-start)*1000
    if verbose:
        print(address, choice, peer, port, len(data), round(ms, 2), 'ms')
    assert choice != 'reject', (address, '断线后仍收到响应')
    assert peer == {'direct': ip(2), 'proxy': ip(3), 'vpn': ip(130)}[choice]
    assert response.status == 200 and hashlib.sha256(data).digest() == hashlib.sha256(payload).digest()
    return ms, port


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
    ports = []
    base = None
    if phase == 'parallel' and len(sys.argv) == 3:
        # 每组 60 个端口，避开实验容器的临时端口区间。
        base = 16000 + 60 * (int(sys.argv[2]) - 1) + 20 * targets.index(target)
    for i in range(1, 21):
        try:
            ms, port = fetch(last, choice, False, start_gate, i, base + i if base else None)
            samples.append(ms)
            ports.append(str(port))
        except TimeoutError:
            samples.append(None)
            ports.append("-")
    report(f'ports {phase} {choice} {",".join(ports)}')
    values = ','.join('timeout' if ms is None else f'{ms:.4f}' for ms in samples)
    report(f'samples {phase} {choice} {values}')
    completed = sorted(ms for ms in samples if ms is not None)
    failures = len(samples) - len(completed)
    summary = f'{phase} {choice} n={len(samples)} timeout={failures}'
    if completed:
        median = statistics.median(completed)
        p95 = completed[math.ceil(len(completed) * .95) - 1]
        summary += f' median={median:.2f}ms p95={p95:.2f}ms'
    report(summary)
    return failures


phase = sys.argv[1]
if phase in ('control', 'reuse', 'same', 'same-control'):
    if phase.startswith('same'):
        fetch(81, 'vpn', sample=1, bind_port=24001)
        time.sleep(1.2)
    else:
        fetch(97, 'direct', sample=1, bind_port=24001)
    port = 24002 if phase.endswith('control') else 24001
    fetch(81, 'vpn', sample=2, bind_port=port)
    sys.exit(0)

if phase in ['native', 'single', 'parallel']:
    targets = [(97, 'direct')]
    if phase == 'parallel':
        targets += [(105, 'proxy'), (81, 'vpn')]
    start_gate = Barrier(len(targets)) if phase == 'parallel' else None
    with ThreadPoolExecutor(max_workers=len(targets)) as pool:
        failures = sum(pool.map(lambda target: measure(target, start_gate), targets))
    sys.exit(int(bool(failures)))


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
