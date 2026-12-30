"""Darwin arm64. Default is read-only network inspection + loopback control."""
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import platform
import re
import secrets
import select
import signal
import socket
import subprocess
import sys
import tempfile
import time

SOURCE = '192.0.2.241'
DEST = '192.0.2.249'
LOCAL = '127.0.0.1'
IP_BOUND_IF = 25  # Darwin netinet/in.h
BINARY = Path(__file__).resolve().parent / '.lab/sing-box'
SHA256 = 'ebc7d91d7d7565d865b9e8bf531250d4304faf2c32c6fe652d0e59646926247d'
ENV = {'PATH': '/usr/bin:/bin:/usr/sbin:/sbin', 'LC_ALL': 'C'}


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def read(*cmd):
    return subprocess.check_output(cmd, env=ENV, text=True, timeout=4)


def lookup(ip, interface=None):
    scope = ['-ifscope', interface] if interface else []
    output = read('/sbin/route', '-n', 'get', *scope, ip)
    fields = dict(re.findall(r'^\s*(\w+):\s*(\S+)', output, re.M))
    require('interface' in fields and 'destination' in fields, 'incomplete lookup')
    return fields


def routes(family):
    for line in read('/usr/sbin/netstat', '-rn', '-f', family).splitlines()[4:]:
        row = line.split()
        if row:
            require(len(row) >= 4, 'unexpected routing table format')
            yield tuple(row[:4])


def prefix(destination):
    if destination == 'default':
        return ipaddress.ip_network('0.0.0.0/0')
    address, _, length = destination.partition('/')
    parts = address.split('.')
    address = '.'.join(parts + ['0'] * (4 - len(parts)))
    return ipaddress.ip_network((address, int(length or len(parts) * 8)), strict=False)


def unused():
    addresses = read('/sbin/ifconfig', '-a')
    connections = read('/usr/sbin/netstat', '-an', '-f', 'inet')
    table = list(routes('inet'))
    for ip in (SOURCE, DEST):
        require(ip not in addresses + connections, ip + ' address/socket in use')
        for destination, gateway, _, _ in table:
            network = prefix(destination)
            require(gateway != ip and (network.prefixlen <= 1 or
                    ipaddress.ip_address(ip) not in network), ip + ' route conflict')
        route = lookup(ip)
        require(route['destination'] in ('default', '0.0.0.0', '128.0.0.0')
                and 'HOST' not in route['flags'], ip + ' non-catchall lookup')
        print('unused', ip, 'no address/socket/specific route, covering route',
              route['destination'], route['interface'])


def snapshot(dev=None):
    interfaces = dict(socket.if_nameindex())
    if dev:
        interfaces.pop(socket.if_nametoindex(dev))
    stable = []
    for family in ('inet', 'inet6'):
        for destination, gateway, flags, name in routes(family):
            if dev and name == dev:
                host = (family == 'inet' and destination in (SOURCE, DEST)
                        and 'H' in flags and (destination == SOURCE or 'I' in flags))
                link_local = family == 'inet6' and destination in (
                    f'fe80::%{dev}/64', f'ff01::%{dev}/32', f'ff02::%{dev}/32', 'ff00::/8')
                require(host or (link_local and 'I' in flags), 'unexpected route on new utun')
            elif 'H' not in flags or 'S' in flags:
                stable.append((family, destination, gateway, name, 'I' in flags))
    dns = read('/usr/sbin/scutil', '--dns')
    require(dns.strip(), 'empty DNS snapshot')
    route = lookup(DEST)
    return {'interfaces': interfaces, 'routes': sorted(stable), 'dns': dns,
            'ordinary': [route.get(k) for k in ('destination', 'mask', 'gateway', 'interface')]}


def compare(before, phase, dev=None):
    current = snapshot(dev)
    changed = [key for key in before if before[key] != current[key]]
    require(not changed, phase + ' changed ' + ', '.join(changed))
    print(phase, 'interfaces, network/static routes, DNS, ordinary destination unchanged')


def config(dev, port):
    return dict(inbounds=[dict(type='tun', interface_name=dev, address=[SOURCE + '/32'],
                               auto_route=False, stack='gvisor')],
                outbounds=[dict(type='direct', tag='local', bind_interface='lo0')],
                route=dict(rules=[
                    dict(ip_cidr=[DEST + '/32'], network='tcp', port=port,
                         action='route', override_address=LOCAL, outbound='local'),
                    dict(action='reject')]))


def exchange(listener, dev, source, destination):
    marker = secrets.token_bytes(32)
    reply = secrets.token_bytes(64)
    index = socket.if_nametoindex(dev)
    with socket.socket() as client:
        client.settimeout(4)
        client.setsockopt(socket.IPPROTO_IP, IP_BOUND_IF, index)
        client.bind((source, 0))
        client.connect((destination, listener.getsockname()[1]))
        require(client.getsockopt(socket.IPPROTO_IP, IP_BOUND_IF) == index, 'lost scope')
        client.sendall(marker)
        target, peer = listener.accept()
        with target:
            target.settimeout(4)
            require(peer[0] == LOCAL and target.recv(32, socket.MSG_WAITALL) == marker,
                    'target source or marker mismatch')
            print('target observed', peer, 'marker', marker.hex(), 'probe via', dev)
            target.sendall(reply)
            target.shutdown(socket.SHUT_WR)
            require(client.recv(64, socket.MSG_WAITALL) == reply, 'bad reply')
        require(client.recv(1) == b'', 'missing target EOF')
        print('reply verified via', dev)


def scoped_route(dev):
    fields = lookup(DEST, dev)
    require(fields['destination'] == DEST and fields['interface'] == dev
            and all(flag in fields['flags'] for flag in ('HOST', 'IFSCOPE')),
            'missing scoped host route')


def supervise(binary, settings):
    # The supervisor owns sing-box. Closing the parent's pipe also stops the core
    # when the outer Python process exits without running its cleanup.
    process = subprocess.Popen([binary, 'run', '-c', settings], env=ENV,
                               cwd=Path(binary).parent, stdin=subprocess.DEVNULL)
    try:
        while process.poll() is None:
            if select.select([sys.stdin], [], [], .1)[0] and not os.read(sys.stdin.fileno(), 1):
                break
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(4)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
    return process.returncode


def test(binary, settings, dev, listener, before):
    stop = []
    for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(sig, lambda signum, frame: stop.append(signum))
    process = subprocess.Popen([sys.executable, '-I', '-S', '-B', __file__,
                                '--supervise', binary, settings], env=ENV, cwd=binary.parent,
                               stdin=subprocess.PIPE, start_new_session=True)
    route_attempted = False
    route = ['/sbin/route', '-n']
    args = ['-host', '-ifscope', dev, DEST, '-interface', dev]
    try:
        for _ in range(60):
            require(not stop and process.poll() is None, 'interrupted or sing-box exited')
            if dev in dict(socket.if_nameindex()).values():
                info = read('/sbin/ifconfig', dev)
                if re.search(r'inet 192\.0\.2\.241 .*netmask 0xffffffff', info):
                    break
            time.sleep(.05)
        else:
            raise RuntimeError('missing utun /32')
        index = socket.if_nametoindex(dev)
        compare(before, 'started', dev)
        require(not stop and process.poll() is None, 'aborted before route')
        route_attempted = True
        read(*route, 'add', *args)
        scoped_route(dev)
        compare(before, 'routed', dev)
        require(not stop and process.poll() is None and socket.if_nametoindex(dev) == index,
                'aborted before probe')
        print('scoped host', DEST, dev, 'ifindex', index)
        exchange(listener, dev, SOURCE, DEST)
        require(not stop and process.poll() is None, 'interrupted during probe')
    finally:
        try:
            if route_attempted and process.poll() is None and socket.if_nametoindex(dev) == index:
                try:
                    scoped_route(dev)
                except (RuntimeError, subprocess.CalledProcessError):
                    # No matching route remains to delete. The final snapshot is still required.
                    pass
                else:
                    read(*route, 'delete', *args)
        finally:
            process.stdin.close()
            if process.poll() is None:
                process.wait(6)
            for _ in range(40):
                if dev not in dict(socket.if_nameindex()).values():
                    break
                time.sleep(.05)
            compare(before, 'stopped')
            unused()
    require(process.returncode == 0 and not stop, 'unclean stop')


def main():
    run = sys.argv[1:] == ['--run']
    require(platform.system() == 'Darwin' and platform.machine() == 'arm64'
            and ((run and os.geteuid() == 0) or (len(sys.argv) == 1 and os.geteuid() != 0)),
            'use ordinary preflight or reviewed privileged --run')
    os.umask(0o077)
    with tempfile.TemporaryDirectory(dir='/private/tmp') as tmp, socket.socket() as listener:
        binary = Path(tmp) / 'sing-box'
        data = BINARY.read_bytes()
        require(hashlib.sha256(data).hexdigest() == SHA256, 'unexpected sing-box')
        binary.write_bytes(data)
        binary.chmod(0o700)
        listener.bind((LOCAL, 0))
        listener.listen(1)
        listener.settimeout(4)
        exchange(listener, 'lo0', LOCAL, LOCAL)
        before = snapshot()
        dev = next('utun%d' % n for n in range(32, 64)
                   if 'utun%d' % n not in before['interfaces'].values())
        settings = Path(tmp) / 'tun.json'
        settings.write_text(json.dumps(config(dev, listener.getsockname()[1])))
        subprocess.run([binary, 'check', '-c', settings], check=True, env=ENV, cwd=tmp, timeout=6)
        unused()
        print('config checked', dev, 'baseline', {k: hashlib.sha256(str(v).encode()).hexdigest()[:16]
                                                 for k, v in before.items()})
        if run:
            test(binary, settings, dev, listener, before)
        else:
            compare(before, 'preflight only')


if __name__ == '__main__':
    if sys.argv[1:2] == ['--supervise'] and len(sys.argv) == 4 and os.geteuid() == 0:
        sys.exit(supervise(*sys.argv[2:]))
    main()
