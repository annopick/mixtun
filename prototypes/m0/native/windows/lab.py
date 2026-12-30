"""Isolated Windows guest probe and independent IPv4 lab target."""
import argparse
import ctypes
import http.client
import json
import platform
import re
import socket
import socketserver
import struct
import subprocess
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler
from pathlib import Path

TARGET = '192.168.77.3'
CLIENT = '192.168.77.2'
SERVICE = '198.18.0.10'
PHASES = ('before', 'active', 'after')
NAME = re.compile(r'(before|active|after)-[0-9a-f]{16}\.m0\.test')


def record(event, **data):
    print(json.dumps(dict(ns=time.time_ns(), event=event, **data)), flush=True)


def answer(packet, ip):
    if len(packet) < 17 or packet[2] & 0xf8 or packet[4:6] != b'\0\1':
        return
    end = 12
    labels = []
    while end < len(packet) and packet[end]:
        size = packet[end]
        if size > 63:
            return
        labels.append(packet[end+1:end+1+size])
        end += size + 1
    if end + 5 > len(packet) or packet[end+3:end+5] != b'\0\1':
        return
    name = b'.'.join(labels).decode('ascii', 'replace').lower()
    valid = bool(NAME.fullmatch(name))
    is_a = packet[end+1:end+3] == b'\0\1'
    body = b''
    if valid and is_a:
        body = struct.pack('!HHHIH4s', 0xc00c, 1, 1, 1, 4, socket.inet_aton(ip))
    header = struct.pack('!5H', 0x8580 if valid else 0x8583, 1, int(bool(body)), 0, 0)
    return name, packet[:2] + header + packet[12:end+5] + body, bool(body)


class DNS(socketserver.BaseRequestHandler):
    def handle(self):
        data, sock = self.request
        result = answer(data, self.server.reply_ip)
        if result:
            name, wire, positive = result
            if NAME.fullmatch(name):
                record('dns', name=name, port=self.server.server_address[1],
                       source=self.client_address[0], positive=positive)
            sock.sendto(wire, self.client_address)


class HTTP(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        name = self.path[1:]
        if not NAME.fullmatch(name):
            self.send_error(404)
            return
        body = name.encode('ascii')
        self.send_response(200)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        record('http', name=name, port=self.server.server_address[1],
               source=self.client_address[0], sent=len(body))


def serve():
    servers = []
    for port, ip in [(53, TARGET), (5354, SERVICE)]:
        server = socketserver.UDPServer((TARGET, port), DNS)
        server.reply_ip = ip
        servers.append(server)
    for port in (8080, 8081):
        servers.append(socketserver.ThreadingTCPServer((TARGET, port), HTTP))
    for server in servers:
        threading.Thread(target=server.serve_forever, daemon=True).start()
    record('ready')
    threading.Event().wait()


def probe(phase, token):
    name = f'{phase}-{token}.m0.test'
    start = time.monotonic_ns()
    addresses = socket.gethostbyname_ex(name + '.')[2]
    record('lookup', name=name, addresses=addresses, elapsed_ns=time.monotonic_ns()-start)
    expected = SERVICE if phase == 'active' else TARGET
    if set(addresses) != {expected}:
        raise ValueError('unexpected OS DNS response')
    conn = http.client.HTTPConnection(addresses[0], 8080, timeout=5)
    try:
        conn.request('GET', '/' + name)
        response = conn.getresponse()
        body = response.read(256)
        if response.status != 200 or body != name.encode('ascii'):
            raise ValueError('HTTP body mismatch')
        record('received', name=name, size=len(body))
    finally:
        conn.close()


def snapshot(phase):
    cmd = """
    $ErrorActionPreference='Stop'
    [Console]::OutputEncoding=[Text.Encoding]::UTF8
    @{
      os=(Get-CimInstance Win32_OperatingSystem).Caption
      cpu=@(Get-CimInstance Win32_Processor | Select-Object Architecture)
      addresses=@(Get-NetIPAddress -AddressFamily IPv4 | Select-Object InterfaceIndex,IPAddress)
      adapters=@(Get-NetAdapter | Select-Object Name,ifIndex,@{n='Status';e={[string]$_.Status}})
      dns=@(Get-DnsClientServerAddress | Select-Object InterfaceIndex,AddressFamily,ServerAddresses)
      routes=@(Get-NetRoute -PolicyStore ActiveStore | Select-Object InterfaceIndex,DestinationPrefix,NextHop,RouteMetric)
      interfaces=@(Get-NetIPInterface | Select-Object InterfaceIndex,AddressFamily,InterfaceMetric,Dhcp)
    } | ConvertTo-Json -Depth 6 -Compress
    """
    state = json.loads(subprocess.check_output(['powershell.exe', '-NoProfile', '-Command', cmd]))
    for rows in state.values():
        if not isinstance(rows, list):
            continue
        rows.sort(key=lambda row: json.dumps(row, sort_keys=True))
    record('snapshot', phase=phase, state=state)
    return state


def prompt(message):
    print(message, file=sys.stderr, flush=True)
    input()


def guest():
    if (sys.platform != 'win32' or sys.getwindowsversion().build < 22000
            or platform.machine().upper() != 'AMD64' or not ctypes.windll.shell32.IsUserAnAdmin()):
        raise RuntimeError('requires administrator on Windows 11 x64 guest')
    token = uuid.uuid4().hex[:16]
    record('run', token=token, os=platform.platform(), machine=platform.machine())
    baseline = snapshot('before')
    up = [a for a in baseline['adapters'] if str(a['Status']) == 'Up']
    if 'Windows 11' not in baseline['os'] or {c['Architecture'] for c in baseline['cpu']} != {9}:
        raise RuntimeError('requires Windows 11 x64 OS')
    if len(up) != 1 or not any(a['IPAddress'] == CLIENT and a['InterfaceIndex'] == up[0]['ifIndex']
                               for a in baseline['addresses']):
        raise RuntimeError('expected single isolated lab NIC')
    if any(r['DestinationPrefix'] in ('0.0.0.0/0', '::/0') for r in baseline['routes']):
        raise RuntimeError('unexpected default route')
    probe('before', token)
    try:
        prompt('Start sing-box in second console, wait for TUN, then Enter here. ')
        active = snapshot('active')
        if not any(a['Name'] == 'mixtunM0' for a in active['adapters']):
            raise RuntimeError('missing TUN')
        probe('active', token)
    finally:
        prompt('Stop sing-box with Ctrl+C in second console, wait for exit, then Enter here. ')
        time.sleep(3)
        restored = snapshot('after')
        record('recovery', equal=restored == baseline)
        probe('after', token)
        if restored != baseline:
            raise RuntimeError('network baseline changed')
    record('complete', token=token)


def audit(path, token):
    rows = [json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines()]
    for phase in PHASES:
        name = f'{phase}-{token}.m0.test'
        events = [r for r in rows if r.get('name') == name]
        dns = [r for r in events if r['event'] == 'dns']
        http = [r for r in events if r['event'] == 'http']
        dp, hp = (5354, 8081) if phase == 'active' else (53, 8080)
        if (not any(r['positive'] for r in dns) or any(r['port'] != dp for r in dns)
                or any(r['source'] != CLIENT for r in events)
                or len(http) != 1 or http[0]['port'] != hp or http[0]['sent'] != len(name)):
            raise ValueError(f'target evidence mismatch: {phase}')
    record('target-ok', token=token)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest='action', required=True)
    commands.add_parser('serve')
    commands.add_parser('guest').add_argument('--isolated-vm', required=True, action='store_true')
    check = commands.add_parser('audit')
    check.add_argument('path')
    check.add_argument('token')
    args = parser.parse_args()
    if args.action == 'serve':
        serve()
    elif args.action == 'guest':
        guest()
    else:
        audit(args.path, args.token)
