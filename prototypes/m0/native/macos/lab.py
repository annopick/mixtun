"""macOS arm64, synthetic loopback only."""
import hashlib
import json
import os
import platform
import signal
import socket
import struct
import subprocess as sp
import tempfile
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BIN = Path(__file__).resolve().parent / '.lab'
LOCAL = '127.0.0.1'
SSL = '/opt/homebrew/opt/openssl@4'
VPN = BIN / 'openvpn/2.7.10/sbin/openvpn'
LIBS = ':'.join([str(BIN / 'pkcs11-helper/1.31.0_1/lib'), SSL + '/lib',
                 '/opt/homebrew/opt/lz4/lib', '/opt/homebrew/opt/lzo/lib'])
children = []
hits = []
payload = os.urandom(1024 * 1024)


def require(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def baseline():
    commands = {'dns': ['scutil', '--dns'], 'interfaces': ['ifconfig', '-l'],
                'default4': ['route', '-n', 'get', 'default'],
                'default6': ['route', '-n', 'get', '-inet6', 'default']}
    result = {}
    for key, cmd in commands.items():
        r = sp.run(cmd, capture_output=True, text=True)
        lines = r.stdout.splitlines()
        if key.startswith('default'):
            lines = [s.strip() for s in lines if s.strip().startswith(('gateway:', 'interface:'))]
        result[key] = [r.returncode, hashlib.sha256('\n'.join(lines).encode()).hexdigest()[:16]]
    return result


def certs():
    def ssl(*args):
        sp.run([SSL + '/bin/openssl', *args], check=True, capture_output=True)
    ssl('req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '1',
        '-subj', '/CN=M0', '-addext', 'basicConstraints=critical,CA:TRUE',
        '-keyout', 'ca.key', '-out', 'ca.crt')
    for name in ('server', 'client'):
        ssl('req', '-new', '-newkey', 'rsa:2048', '-nodes', '-subj', '/CN=' + name,
            '-keyout', name + '.key', '-out', 'req')
        Path('ext').write_text('keyUsage=digitalSignature,keyEncipherment\n'
                               'subjectAltName=DNS:edge.test\nextendedKeyUsage=' + name + 'Auth\n')
        ssl('x509', '-req', '-in', 'req', '-CA', 'ca.crt', '-CAkey', 'ca.key',
            '-CAcreateserial', '-days', '1', '-extfile', 'ext', '-out', name + '.crt')


def start(name, binary, *args, config=None):
    if config:
        Path(name + '.json').write_text(json.dumps(config))
        args = ('run', '-c', os.path.abspath(name + '.json'))
    env = dict(os.environ)
    if binary == VPN:
        env['DYLD_LIBRARY_PATH'] = LIBS
    with open(name + '.log', 'w') as log:
        p = sp.Popen([binary, *args], stdout=log, stderr=sp.STDOUT, env=env)
    children.append(p)
    return p


def stop(p):
    if p.poll() is None:
        p.terminate()
        try:
            p.wait(4)
        except sp.TimeoutExpired:
            p.kill()
            p.wait()


def ready(name, p, marker, timeout=12):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        log = Path(name + '.log').read_text(errors='replace')
        if p.poll() is not None:
            break
        if marker in log:
            return log
        time.sleep(.05)
    raise RuntimeError(f'{name} missing {marker}, exit={p.poll()}')


def port(kind=socket.SOCK_STREAM):
    with socket.socket(type=kind) as s:
        s.bind((LOCAL, 0))
        return s.getsockname()[1]


def vpn(proto):
    udp = proto == 'udp'
    listen = str(port(socket.SOCK_DGRAM if udp else socket.SOCK_STREAM))
    for role, peer in [('server', 'client'), ('client', 'server')]:
        args = ['--dev', 'null', '--ifconfig-noexec', '--route-noexec', '--local', LOCAL,
                '--proto', 'udp4' if udp else 'tcp4-' + role, '--tls-' + role,
                '--ca', 'ca.crt', '--cert', role + '.crt', '--key', role + '.key',
                '--remote-cert-tls', peer, '--ping', '1', '--verb', '4']
        if role == 'server':
            args += ['--dh', 'none', '--lport', listen]
        else:
            args += ['--remote', LOCAL, listen, '--lport', '0']
        p = start(role, VPN, *args)
        if role == 'server':
            server = p
            time.sleep(.25)
    for name, proc in [('client', p), ('server', server)]:
        log = ready(name, proc, 'Initialization Sequence Completed')
        require('VERIFY OK: depth=0' in log, 'peer verification')
    print('OpenVPN', proto, 'both VERIFY OK depth=0, Initialization Sequence Completed')
    return server, p


def xray(edge, socks, target):
    user = dict(id=str(uuid.uuid4()))
    tls = dict(alpn=['h2'], serverName='edge.test')
    stream = dict(network='xhttp', security='tls',
                  xhttpSettings=dict(path='/lab', mode='packet-up'))
    inbound = dict(protocol='vless', listen=LOCAL, port=edge,
                   settings=dict(clients=[user], decryption='none'),
                   streamSettings=dict(stream, tlsSettings=dict(tls, certificates=[
                       dict(certificateFile=os.path.abspath('server.crt'), keyFile=os.path.abspath('server.key'))])))
    restrict = dict(rules=[
        dict(type='field', ip=[LOCAL + '/32'], port=str(target), outboundTag='allowed'),
        dict(type='field', network='tcp,udp', outboundTag='blocked')])
    server = dict(log=dict(loglevel='info'), inbounds=[inbound], routing=restrict, outbounds=[
        dict(protocol='blackhole', tag='blocked'), dict(protocol='freedom', tag='allowed')])
    tls.update(disableSystemRoot=True, certificates=[dict(certificateFile=os.path.abspath('ca.crt'), usage='verify')])
    node = dict(address=LOCAL, port=edge, users=[dict(user, encryption='none')])
    client = dict(inbounds=[dict(protocol='socks', listen=LOCAL, port=socks)],
                  outbounds=[dict(protocol='vless', settings=dict(vnext=[node]),
                                  streamSettings=dict(stream, tlsSettings=tls))])
    return server, client


def sing(socks, target, upstream=None, control=None):
    def inbound(port, tag):
        return dict(type='socks', listen=LOCAL, listen_port=port, tag=tag)

    inputs = [inbound(socks, 'main')]
    outputs = [dict(type='direct', tag='direct')]
    if upstream:
        inputs.append(inbound(control, 'control'))
        outputs.append(dict(type='socks', tag='proxy', server=LOCAL, server_port=upstream))
    rules = [dict(ip_cidr=[LOCAL + '/32'], port=target, inbound=[item['tag']],
                  action='route', outbound='proxy' if upstream and item['tag'] == 'main' else 'direct')
             for item in inputs]
    return dict(inbounds=inputs, outbounds=outputs, route=dict(rules=rules + [dict(action='reject')]))


class Target(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        hits.append((self.path, self.client_address[0]))
        self.send_response(200)
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def probe(target, proxy):
    marker = '/' + uuid.uuid4().hex
    begin = time.perf_counter()
    with socket.create_connection((LOCAL, proxy or target), timeout=4) as s, s.makefile('rb') as f:
        if proxy:
            s.sendall(b'\x05\x01\x00')
            require(f.read(2) == b'\x05\x00', 'SOCKS hello')
            s.sendall(b'\x05\x01\x00\x01' + socket.inet_aton(LOCAL) + struct.pack('!H', target))
            if f.read(4) != b'\x05\x00\x00\x01':
                raise ConnectionError('SOCKS connect')
            f.read(6)
        s.sendall(f'GET {marker} HTTP/1.0\r\nHost: 127.0.0.1\r\n\r\n'.encode())
        while True:
            line = f.readline(4096)
            if not line:
                raise ConnectionError('no HTTP response')
            if line == b'\r\n':
                break
        body = f.read(len(payload))
        if not body:
            raise ConnectionError('empty')
        require(body == payload and hits[-1] == (marker, LOCAL), 'body/source mismatch')
    return round((time.perf_counter() - begin) * 1000, 3)


def run(target):
    certs()
    for p in vpn('tcp'):
        stop(p)
    peers = vpn('udp')
    edge, socks, direct, combo, control = [port() for _ in range(5)]
    server, client = xray(edge, socks, target)

    def launch(name, config, binary='xray'):
        p = start(name, BIN / binary, config=config)
        ready(name, p, 'started')
        return p

    remote = launch('edge', server)
    launch('node', client)
    launch('direct', sing(direct, target), 'sing-box')
    launch('combo', sing(combo, target, socks, control), 'sing-box')
    paths = [('native', None), ('sing-direct', direct), ('xray', socks), ('sing-xray', combo)]
    print('round,path,ms,bytes,source')
    for i in range(6):
        for name, proxy in paths[i % 4:] + paths[:i % 4]:
            print(i, name, probe(target, proxy), len(payload), hits[-1][1], sep=',')
    edge_hits = Path('edge.log').read_text().count(f'accepted tcp:{LOCAL}:{target}')
    print('Xray server accepted', edge_hits)
    require(edge_hits == 12, 'Xray access count')
    stop(remote)
    before = len(hits)
    try:
        probe(target, combo)
    except (ConnectionError, socket.timeout):
        pass
    else:
        raise RuntimeError('unexpected fallback')
    require(len(hits) == before, 'target hit while edge down')
    print('edge down, combo hits=0, same-process direct ms', probe(target, control))
    launch('edge', server)
    print('edge restored, combo ms', probe(target, combo))
    require(all(p.poll() is None for p in peers), 'OpenVPN exited')
    for p in peers:
        stop(p)
    print('OpenVPN stopped, combo ms', probe(target, combo))
    vpn('udp')
    print('OpenVPN restarted, combo ms', probe(target, combo))


def main():
    require(platform.system() == 'Darwin' and platform.machine() == 'arm64' and os.getuid() != 0,
            'requires unprivileged macOS arm64')
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    os.umask(0o077)
    before = baseline()
    print('before', before)
    with tempfile.TemporaryDirectory() as tmp, ThreadingHTTPServer((LOCAL, 0), Target) as http:
        os.chdir(tmp)
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        try:
            run(http.server_port)
        finally:
            for p in reversed(children):
                stop(p)
            http.shutdown()
            os.chdir(BIN)
    after = baseline()
    print('after', after, 'children reaped', len(children))
    require(all(v[0] == 0 for v in before.values()), 'incomplete baseline')
    require(before == after, 'baseline changed')


if __name__ == '__main__':
    main()
